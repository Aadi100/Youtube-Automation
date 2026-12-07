"""What a category is about, in words an AI prompt can use. A category has a **type**: the built-in *Video game* or *Any other topic*, or a type the person added
(cooking, news, fitness, football ...) with its own wording and its own starting values.

Prompts and picture prompts ask this module, so a topic is never called a game and a game keeps its game-specific wording (its look, vehicles, characters).
The type id is stored on the category (`kind`); older categories have none and count as games.

A type holds:
  * `ai_about`  how a prompt names a category of this type; `{name}` is replaced by the category,
  * `ai_art`    the picture style sentence,
  * `twitch`    whether categories of this type have Twitch categories to search,
  * `searches`  starting YouTube searches for a new category of this type (one per line, each with `{name}`),
  * `hashtags`  starting hashtags (comma separated, `{name}` allowed),
  * `description` the person's own words about the type.
A category can also carry `notes`: a short text from the owner that is added to the AI prompts about that category.
"""
import re
from typing import Dict, List, Optional, Tuple

BUILTIN: Dict[str, Dict] = {
    "game": {"id": "game", "name": "Video game", "description": "A video game: its season, patches, characters and funny moments.", "ai_about": "the video game {name}",
             "ai_art": "in the style of the video game {name}", "twitch": True, "searches": "", "hashtags": "", "builtin": True},
    "topic": {"id": "topic", "name": "Any other topic", "description": "Anything else: cooking, sport, music, news, science.", "ai_about": "{name}",
              "ai_art": "about {name}, in a vivid cinematic photographic style", "twitch": False, "searches": "", "hashtags": "", "builtin": True},
}
DEFAULT_ABOUT = "{name} ({type} content)"
DEFAULT_ART = "about {name}, in a vivid cinematic photographic style"
NOTES_MAX = 300
MAX_SEARCHES = 6
MAX_TAGS = 10

_WORDS = re.compile(r"https?://\S+|www\.\S+|@\w+")


def _fill(tpl: str, name: str, type_name: str = "") -> str:
    return str(tpl).replace("{name}", name).replace("{type}", type_name)


def clean_tpl(s, n: int) -> str:
    """One line of plain words for a template: no links, no @names, and no {word} except {name} and {type}."""
    s = _WORDS.sub("", str(s or ""))
    s = re.sub(r"[\x00-\x1f\x7f]+", " ", s).replace("{name}", "\x01N").replace("{type}", "\x01T")
    s = s.replace("{", "").replace("}", "").replace("\x01N", "{name}").replace("\x01T", "{type}")
    return " ".join(s.split())[:n].strip()


def clean_notes(s) -> str:
    """The owner's notes about a category: one short paragraph of plain words (it goes into AI prompts, so no {words}, links or control characters)."""
    return clean_tpl(s, NOTES_MAX).replace("{name}", "").replace("{type}", "").strip()


def clean_searches(s) -> str:
    """Starting searches, one per line (at most 6): every line has to contain {name}, so it is about the category."""
    lines = []
    for raw in re.split(r"[\r\n]+", str(s or "")):
        line = clean_tpl(raw, 80)
        if not line:
            continue
        if "{name}" not in line:
            raise ValueError("Every starting search needs {name} in it, for example: {name} best moments")
        if line.lower() not in [x.lower() for x in lines]:
            lines.append(line)
    return "\n".join(lines[:MAX_SEARCHES])


def clean_tags(s) -> str:
    """Starting hashtags as 'a, b, {name}Clips': letters, numbers and _ only (at most 10)."""
    raw = s if isinstance(s, list) else re.split(r"[,\s]+", str(s or ""))
    out = []
    for x in raw:
        x = str(x).lstrip("#").replace("{name}", "\x01")
        x = re.sub(r"[^A-Za-z0-9_\x01]", "", x).replace("\x01", "{name}")[:30]
        if x and x.lower() not in [y.lower() for y in out]:
            out.append(x)
    return ", ".join(out[:MAX_TAGS])


def _td(d, builtin: bool = False) -> Dict:
    g = (lambda k, dflt="": (d.get(k) if isinstance(d, dict) else getattr(d, k, None)) or dflt)
    return {"id": str(g("id")), "name": g("name", "Topic"), "description": g("description"), "ai_about": g("ai_about", DEFAULT_ABOUT), "ai_art": g("ai_art", DEFAULT_ART),
            "twitch": bool(g("twitch", False)), "searches": g("searches"), "hashtags": g("hashtags"), "builtin": builtin}


def get_type(tid: Optional[str]) -> Dict:
    """The type with this id (a built-in or one a person added). An unknown or missing id is a game, like before types existed."""
    if tid in BUILTIN:
        return BUILTIN[tid]
    if tid:
        try:
            from app.models import CategoryType
            d = CategoryType.objects(id=str(tid)).first()
            if d:
                return _td(d)
        except Exception:
            pass
    return BUILTIN["game"]


def types_for(uid: Optional[str]) -> List[Dict]:
    """The built-in types, then the ones this person added."""
    out = [dict(t) for t in BUILTIN.values()]
    try:
        from app.models import CategoryType
        for d in CategoryType.objects(user_id=str(uid)).order_by("created_at") if uid else []:
            out.append(_td(d))
    except Exception:
        pass
    return out


def type_exists(tid: str, uid: Optional[str]) -> bool:
    return tid in BUILTIN or any(t["id"] == tid for t in types_for(uid))


def hashtag_word(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", str(name or ""))


def starter(name: str, tid: Optional[str], uid: Optional[str] = None) -> Tuple[str, List[str]]:
    """(YouTube searches, hashtags) a new category of this type starts with; ('', []) when the type has no starting values."""
    t = next((x for x in types_for(uid) if x["id"] == tid), None) or get_type(tid)
    word = hashtag_word(name)
    searches = [l.replace("{name}", name) for l in (t.get("searches") or "").split("\n") if l.strip()]
    tags = [x.strip().replace("{name}", word) for x in (t.get("hashtags") or "").split(",") if x.strip()]
    tags = [x for x in dict.fromkeys(tags) if x and re.fullmatch(r"[A-Za-z0-9_]+", x)]
    return "\n".join(searches[:MAX_SEARCHES]), tags[:MAX_TAGS]


def _game(name: str):
    try:
        from app.models import Game, scope
        return Game.objects(name=name, **scope(None)).first() or Game.objects(name=name).first()
    except Exception:
        return None


def kind_of(name: str, kind: Optional[str] = None) -> str:
    """The type id of a category name ('game' for an empty name or an older category with no type)."""
    if kind:
        return kind
    if not name:
        return "game"
    g = _game(name)
    return (getattr(g, "kind", None) if g else None) or "game"


def about(name: str, kind: Optional[str] = None) -> str:
    """'the video game Fortnite', 'cooking', or whatever the type says. The owner's notes about the category follow, when there are any."""
    t = get_type(kind_of(name, kind))
    text = _fill(t["ai_about"], str(name or "this topic"), t["name"])
    g = _game(name) if name else None
    notes = clean_notes(getattr(g, "notes", "") if g else "")
    return f'{text} (notes from the channel owner: "{notes}")' if notes else text


def noun(name: str, kind: Optional[str] = None) -> str:
    return get_type(kind_of(name, kind))["name"]


def art_style(name: str, kind: Optional[str] = None, cleaned: Optional[str] = None) -> str:
    """The picture-prompt part: 'in the style of the video game X' or the type's own style."""
    n = re.sub(r"\s+", " ", (cleaned if cleaned is not None else name) or "").strip() or "video game"
    t = get_type(kind_of(name, kind))
    return _fill(t["ai_art"], n, t["name"])

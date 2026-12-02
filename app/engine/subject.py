"""What a category is about, in words an AI prompt can use. A category is either a video **game** or any **other topic** (cooking, space, fitness, ...).

Prompts used to say "the video game X". They now ask this module, so a topic is never called a game and a game keeps its game-specific wording
(its look, vehicles, characters). The type is stored on the category (`kind`); older categories have none and count as games.
"""
import re
from typing import Optional

KINDS = ("game", "topic")


def kind_of(name: str, kind: Optional[str] = None) -> str:
    """'game' or 'topic' for a category name. An empty name (no category) is treated as a game, like before."""
    if kind in KINDS:
        return kind
    if not name:
        return "game"
    try:
        from app.models import Game, scope
        g = Game.objects(name=name, **scope(None)).first() or Game.objects(name=name).first()
        k = getattr(g, "kind", None) if g else None
        return k if k in KINDS else "game"
    except Exception:
        return "game"


def about(name: str, kind: Optional[str] = None) -> str:
    """'the video game Fortnite' or 'cooking'."""
    return f"the video game {name}" if kind_of(name, kind) == "game" else str(name or "this topic")


def noun(name: str, kind: Optional[str] = None) -> str:
    return "Game" if kind_of(name, kind) == "game" else "Topic"


def art_style(name: str, kind: Optional[str] = None, cleaned: Optional[str] = None) -> str:
    """The sentence part for picture prompts: 'in the style of the video game X' or 'about cooking, a vivid cinematic photo style'."""
    n = re.sub(r"\s+", " ", (cleaned if cleaned is not None else name) or "").strip() or "video game"
    if kind_of(name, kind) == "game":
        return f"in the style of the video game {n}"
    return f"about {n}, in a vivid cinematic photographic style"

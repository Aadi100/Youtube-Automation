"""'Make with AI' for a category type: from a name and a sentence, the AI proposes how categories of this type are described, how their pictures look,
whether they are on Twitch, and the searches and hashtags a new category starts with. Nothing is saved here; the member checks it and saves.
"""
import json
from typing import Dict

from app.engine import subject


def _json(text: str) -> Dict:
    a, b = (text or "").find("{"), (text or "").rfind("}")
    try:
        d = json.loads(text[a:b + 1]) if 0 <= a < b else {}
    except ValueError:
        d = {}
    if not isinstance(d, dict) or not d:
        raise RuntimeError("The AI answer could not be understood. Try again.")
    return d


def make(name: str, description: str = "") -> Dict:
    """Returns {description, ai_about, ai_art, twitch, searches, hashtags} in the shape the type form saves. Raises RuntimeError with a plain message."""
    from app.engine import llm
    name = subject.clean_tpl(name, 30).replace("{name}", "").replace("{type}", "").strip()
    description = subject.clean_notes(description)[:200]
    if len(name) < 2:
        raise RuntimeError("Type a name for the type first.")
    prompt = ("You set up a CATEGORY TYPE for Clip Studio, a tool that makes short YouTube videos about a topic. A type is a kind of topic that many categories share "
              "(for example Cooking, Football, News, Fitness). Each category of the type is one concrete subject (Pasta, Real Madrid, ...).\n"
              f'Type name: "{name}"\n' + (f'What the owner says about it: "{description}"\n' if description else "") +
              "Words in curly brackets are replaced later: {name} is the category (for example Pasta). Use {name} exactly like that and no other curly brackets. "
              "No links, no @names, no hashtag signs. Simple words.\n"
              'Answer with ONE JSON object and nothing else: {"description": "one sentence, at most 150 characters, what this type is", '
              '"ai_about": "how a prompt should name one category of this type, with {name}, at most 100 characters, for example: the cooking topic {name}", '
              '"ai_art": "a picture style for thumbnails and scenes, with {name}, at most 140 characters, for example: about {name}, bright food photography", '
              '"twitch": true only if categories of this type usually stream live under a Twitch category (games, talk shows, music, sport watch-alongs) else false, '
              '"searches": ["4 to 6 different YouTube searches that find fresh, popular videos of a category of this type; every one has {name} in it and 3 to 8 words"], '
              '"hashtags": ["5 to 8 hashtags without the # sign; one of them can use {name}, for example {name}Recipes"]}')
    d = _json(llm.generate("metadata", prompt, json_mode=True, timeout=60))
    searches = d.get("searches") if isinstance(d.get("searches"), list) else []
    good = []
    for s in searches:                                                   # a search without {name} would be the same for every category: drop it
        line = subject.clean_tpl(s, 80)
        if "{name}" in line and line.lower() not in [x.lower() for x in good]:
            good.append(line)
    about = subject.clean_tpl(d.get("ai_about"), 120)
    art = subject.clean_tpl(d.get("ai_art"), 160)
    if "{name}" not in about:
        about = f"{name.lower()}: {{name}}"
    if "{name}" not in art:
        art = ""
    return {"description": subject.clean_tpl(d.get("description"), 200).replace("{name}", "").replace("{type}", ""), "ai_about": about, "ai_art": art,
            "twitch": bool(d.get("twitch")) is True, "searches": "\n".join(good[:subject.MAX_SEARCHES]), "hashtags": subject.clean_tags(d.get("hashtags") if isinstance(d.get("hashtags"), list) else [])}

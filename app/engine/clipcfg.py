"""'What to clip' settings, edited on the dashboard (Settings -> What to clip) and read by every part of the clipper.

Stored in MongoDB (collection `settings`, document "clipping") so changes apply to the very next run - no restart.
The moment types, your own ideas and the 'never clip' list are written into the instructions the AI receives
(DeepSeek / Gemini), so they steer which moments it picks and how it scores them.
"""
import json
import os
import re
from typing import Dict, List, Optional

# id, name, what it means (this wording goes to the AI), on by default
TYPES = [
    ("funny", "Funny moments & fails", "laugh-out-loud moments, awkward fails, chaotic mistakes and jokes that land", True),
    ("hype", "Hype & clutch plays", "big wins, comebacks, perfect plays and 'no way' moments", True),
    ("shock", "Shocking & surprising", "sudden twists, unexpected events, jump scares and disbelief", True),
    ("emotion", "Emotional reactions", "rage, joy, screaming, tears and speechless reactions", True),
    ("conflict", "Competition & conflict", "rivalries, arguments, trash talk and intense duels", True),
    ("quotes", "Quotable one-liners", "memorable lines viewers will repeat or comment on", True),
    ("chaos", "Chaos & destruction", "explosions, police chases, crashes and over-the-top mayhem", True),
    ("skill", "Impressive skill", "tricks, outplays, great aim, driving or speedrun tech", False),
    ("glitch", "Glitches & bugs", "funny physics, broken AI and unexpected game bugs", False),
    ("story", "Story & reveals", "plot twists, secrets and first reactions to big reveals", False),
    ("news", "Release news & first impressions", "launch reactions, first looks and trailer breakdowns", False),
]
BASE_LOOK = "a strong hook in the first 3 seconds and a clear payoff"
BASE_AVOID = ("intros, waiting, menus, long explanations and ads; ANY sexual, nude or suggestive material; hate; graphic gore")

DEFAULT: Dict = {
    "types": {t[0]: t[3] for t in TYPES},
    "custom": [],            # your own ideas, one per line
    "avoid": [],             # things never to clip, one per line
    "clip_seconds": 45,      # length of a clip cut from a long video (live clips are scaled to match)
    "min_score": 60,         # AI score a moment from a long video needs (live moments need this minus 20)
    "live_sensitivity": "normal",   # strict | normal | loose: how big a loudness / chat spike must be
    "moments_per_video": 4,  # best moments taken from one long video (the extras go to the clip bank)
    "bank_days": 4,          # how long a banked moment is kept before it expires
}


def _clean_lines(v, limit: int = 12, width: int = 140) -> List[str]:
    items = v if isinstance(v, list) else str(v or "").splitlines()
    out = []
    for x in items:
        x = " ".join(str(x).split())[:width]
        if x and x.lower() not in [o.lower() for o in out]:
            out.append(x)
    return out[:limit]


SOURCE_CHOICES = ("youtube", "twitch")      # where automatic search can look (Kick has no way to search clips by game)


def sources(uid: Optional[str] = None) -> List[str]:
    """Where THIS account's videos look for clips (Settings -> Clip sources): everything that can be searched until the account chooses."""
    try:
        from app.models import Setting
        s = (Setting.find_one(id=_doc_id(uid)) or {}).get("sources")
        if isinstance(s, list):
            keep = [x for x in SOURCE_CHOICES if x in s]
            if keep:
                return keep
    except Exception:
        pass
    return list(SOURCE_CHOICES)


def save_sources(uid, items) -> List[str]:
    if not isinstance(items, list):
        raise ValueError("sources must be a list")
    keep = [x for x in SOURCE_CHOICES if x in [str(i).lower() for i in items]]
    if not keep:
        raise ValueError("Choose at least one place to look for clips.")
    from app.models import Setting
    Setting.set_fields(_doc_id(uid), {"sources": keep}, upsert=True)
    return keep


def trending_on(uid: Optional[str] = None) -> bool:
    """Has this account chosen Trending mode as its default (the Create page starts with it on, and scheduled videos use it)? Off until it does."""
    try:
        from app.models import Setting
        return bool((Setting.find_one(id=_doc_id(uid)) or {}).get("trending"))
    except Exception:
        return False


def save_trending(uid, on) -> bool:
    from app.models import Setting
    Setting.set_fields(_doc_id(uid), {"trending": bool(on)}, upsert=True)
    return bool(on)


def cc_on(uid: Optional[str] = None) -> bool:
    """Has this account chosen Creative Commons mode as its default (the Create page starts with it on, and scheduled videos use it)? Off until it does."""
    try:
        from app.models import Setting
        return bool((Setting.find_one(id=_doc_id(uid)) or {}).get("cc"))
    except Exception:
        return False


def save_cc(uid, on) -> bool:
    from app.models import Setting
    Setting.set_fields(_doc_id(uid), {"cc": bool(on)}, upsert=True)
    return bool(on)


def ai_saver_on(uid: Optional[str] = None) -> bool:
    """Has this account switched the AI saver on (Settings -> AI saver)? Off until it does."""
    try:
        from app.models import Setting
        return bool((Setting.find_one(id=_doc_id(uid)) or {}).get("ai_saver"))
    except Exception:
        return False


def save_ai_saver(uid, on) -> bool:
    from app.models import Setting
    Setting.set_fields(_doc_id(uid), {"ai_saver": bool(on)}, upsert=True)
    return bool(on)


def pref(uid: Optional[str], name: str, default=None):
    """One small per-account choice (the same settings document as the clipping choices). `default` when the account never chose."""
    try:
        from app.models import Setting
        v = (Setting.find_one(id=_doc_id(uid)) or {}).get(name)
        return default if v is None else v
    except Exception:
        return default


def save_pref(uid, name: str, value):
    from app.models import Setting
    Setting.set_fields(_doc_id(uid), {name: value}, upsert=True)
    return value


NARRATION_STYLES = [("default", "The usual style", ""),
                    ("hype", "Hype: loud, excited, like a sports caster", "Write it hyped up and energetic, like an excited sports commentator. Short punchy lines."),
                    ("funny", "Funny: jokes and playful roasting", "Write it funny. Light jokes and playful teasing, never mean or about real people's looks."),
                    ("calm", "Calm explainer: clear and friendly", "Write it as a calm, friendly explainer. Say clearly what happens and why it matters."),
                    ("sarcastic", "Sarcastic: dry and witty", "Write it dry and sarcastic, with witty understatement. Never insult anyone."),
                    ("story", "Storyteller: a mini story", "Tell it like a very short story: set the scene, build up, then the turn."),
                    ("news", "News reporter: serious and factual", "Write it like a news reporter covering a breaking story: serious, factual, in short sentences.")]
SPIKE_MODES = [("off", "Off"), ("alert", "Tell me (I decide)"), ("auto", "Tell me and make the Short by itself")]
GROWTH = {   # name -> (kind, default, label, help)          the small per-account choices of "Protection and growth" (Settings)
    "risk_hold": ("bool", True, "Hold risky videos for my review", "A video that looks like reused content is not put on YouTube by itself. You see why and decide."),
    "narration_style": ("choice", "default", "Commentary style", "How the AI commentary on your Shorts sounds."),
    "context_card": ("bool", False, "Add a short context card", "A line at the start of a Short that says who and what you are seeing. It is more of your own work in the video."),
    "analytics_on": ("bool", True, "Read my YouTube results", "Reads each video's views, watch time and how many stayed to watch from YouTube and shows them next to the video."),
    "spike_mode": ("choice", "off", "Spike alerts", "Watches Twitch for a clip that suddenly takes off for your games."),
    "spike_auto_per_day": ("int", 2, "Most Shorts made by themselves per day", "A limit so spike alerts can never use up your tokens."),
    "spike_min_views": ("int", 300, "A clip must have at least this many views", "Ignore small clips, however fast they grow."),
}


def growth_payload(uid) -> Dict:
    out = []
    for k, (kind, default, label, help_) in GROWTH.items():
        item = {"key": k, "kind": kind, "label": label, "help": help_, "value": pref(uid, k, default), "default": default}
        if k == "narration_style":
            item["options"] = [{"id": a, "label": b} for a, b, _ in NARRATION_STYLES]
        elif k == "spike_mode":
            item["options"] = [{"id": a, "label": b} for a, b in SPIKE_MODES]
        elif kind == "int":
            item["min"], item["max"] = (1, 10) if k == "spike_auto_per_day" else (50, 100000)
        out.append(item)
    return {"prefs": out}


def save_growth(uid, data: Dict) -> Dict:
    """Save the choices that were sent (unknown names are ignored; a wrong value is refused with a plain message)."""
    for k, v in (data or {}).items():
        if k not in GROWTH:
            continue
        kind, default = GROWTH[k][0], GROWTH[k][1]
        if kind == "bool":
            v = bool(v)
        elif kind == "int":
            try:
                v = int(v)
            except (TypeError, ValueError):
                raise ValueError(f"{GROWTH[k][2]}: write a whole number.")
            lo, hi = (1, 10) if k == "spike_auto_per_day" else (50, 100000)
            if not lo <= v <= hi:
                raise ValueError(f"{GROWTH[k][2]}: choose a number from {lo} to {hi}.")
        else:
            ok = {a for a, *_ in (NARRATION_STYLES if k == "narration_style" else SPIKE_MODES)}
            if v not in ok:
                raise ValueError(f"{GROWTH[k][2]}: choose one of the listed options.")
        save_pref(uid, k, v)
    return growth_payload(uid)


def narration_hint(uid: Optional[str] = None) -> str:
    """The sentence added to the commentary prompt for this account's chosen style ('' for the usual style)."""
    st = pref(uid, "narration_style", "default")
    return next((h for k, _, h in NARRATION_STYLES if k == st), "")


def risk_hold_on(uid: Optional[str] = None) -> bool:
    """Hold videos that look like reused content for the member's review instead of uploading them by themselves? On until the member switches it off."""
    return bool(pref(uid, "risk_hold", True))


def _doc_id(uid: Optional[str] = None) -> str:
    u = uid or os.environ.get("CLIPSTUDIO_USER_ID")
    return f"clipping:{u}" if u else "clipping"


def load(uid: Optional[str] = None) -> Dict:
    cfg = {**DEFAULT, "types": dict(DEFAULT["types"])}
    try:
        from app.models import Setting
        doc = Setting.find_one(id=_doc_id(uid)) or {}
        for k in ("custom", "avoid"):
            if k in doc:
                cfg[k] = _clean_lines(doc[k])
        for k, lo, hi in (("clip_seconds", 20, 58), ("min_score", 30, 95), ("moments_per_video", 1, 8), ("bank_days", 1, 30)):
            if k in doc:
                try:
                    cfg[k] = max(lo, min(hi, int(doc[k])))
                except (TypeError, ValueError):
                    pass
        if doc.get("live_sensitivity") in ("strict", "normal", "loose"):
            cfg["live_sensitivity"] = doc["live_sensitivity"]
        if isinstance(doc.get("types"), dict):
            for tid in cfg["types"]:
                if tid in doc["types"]:
                    cfg["types"][tid] = bool(doc["types"][tid])
    except Exception:
        pass
    return cfg


def save(data: Dict, uid: Optional[str] = None) -> Dict:
    cur = load(uid)
    upd: Dict = {}
    if isinstance(data.get("types"), dict):
        upd["types"] = {tid: bool(data["types"].get(tid, cur["types"][tid])) for tid in cur["types"]}
    for k in ("custom", "avoid"):
        if k in data:
            upd[k] = _clean_lines(data[k])
    for k, lo, hi in (("clip_seconds", 20, 58), ("min_score", 30, 95), ("moments_per_video", 1, 8), ("bank_days", 1, 30)):
        if k in data:
            upd[k] = max(lo, min(hi, int(data[k])))
    if data.get("live_sensitivity") in ("strict", "normal", "loose"):
        upd["live_sensitivity"] = data["live_sensitivity"]
    if upd:
        from app.models import Setting
        Setting.set_fields(_doc_id(uid), upd, upsert=True)
    return load(uid)


# ---- "what do you want THIS time": chosen on the Create page for one video only (never saved to the settings) ----
# id, name, what it means (this wording goes to the AI), words that show up in titles and searches
WANT = [
    ("reaction", "Reactions", "a person clearly reacting to something: shock, disbelief, laughing, screaming, a jaw-drop, 'no way' or 'what was that' moments", ["reaction", "reacts", "reacting", "no way", "omg"]),
    ("fight", "Fights", "fights and combat: fist fights, brawls, shootouts, gun battles, melee, duels, someone attacking or being attacked", ["fight", "brawl", "shootout", "gunfight", "battle", "duel"]),
    ("funny", "Funny moments", "laugh-out-loud moments, jokes that land and chaotic mistakes", ["funny", "hilarious", "lol", "moments"]),
    ("fail", "Fails", "fails and blunders: a plan that goes wrong, a crash, a clumsy mistake", ["fail", "fails", "blunder", "oops"]),
    ("clutch", "Clutch & skill", "impressive skill: a clutch win, a comeback, a perfect play, great aim or driving", ["clutch", "insane", "skill", "outplay"]),
    ("chaos", "Chases & crashes", "police chases, car crashes, explosions and over-the-top mayhem", ["chase", "crash", "explosion", "wreck", "mayhem"]),
    ("scary", "Scary & jump scares", "scary moments and jump scares where someone gets a fright", ["scary", "jump scare", "jumpscare", "terrifying"]),
    ("rage", "Rage", "anger, rage, someone losing their temper or shouting at the game", ["rage", "angry", "furious", "tilt"]),
    ("epic", "Epic moments", "big cinematic, 'wow' moments that feel huge", ["epic", "cinematic", "legendary"]),
    ("story", "Story & reveals", "plot twists, secrets and first reactions to big reveals or trailers", ["reveal", "twist", "first reaction", "trailer"]),
    ("glitch", "Glitches & bugs", "funny physics, broken AI and unexpected game bugs", ["glitch", "bug", "broken"]),
]
WANT_IDS = {w[0] for w in WANT}


def want_options() -> List[Dict]:
    return [{"id": w[0], "name": w[1], "desc": w[2]} for w in WANT]


def clean_want(d) -> Optional[Dict]:
    """What the member asked for this time -> {kinds, text, strict}, or None when they asked for nothing in particular (any moment)."""
    if not isinstance(d, dict):
        return None
    kinds = [k for k in dict.fromkeys(str(x) for x in (d.get("kinds") if isinstance(d.get("kinds"), list) else [])) if k in WANT_IDS][:4]
    text = " ".join(str(d.get("text") or "").split())[:200]
    if not kinds and not text:
        return None
    return {"kinds": kinds, "text": text, "strict": bool(d.get("strict", True))}


def want() -> Optional[Dict]:
    """The request for the video being made right now (the server passes it to the run as CLIP_WANT)."""
    try:
        return clean_want(json.loads(os.environ.get("CLIP_WANT") or "null"))
    except ValueError:
        return None


def want_words(w: Optional[Dict]) -> List[str]:
    """Words that suggest a title or search result is the wanted kind of moment."""
    if not w:
        return []
    words = [x for k in w["kinds"] for row in WANT if row[0] == k for x in row[3]]
    words += [t for t in re.findall(r"[a-z0-9']{4,}", w["text"].lower()) if t not in ("that", "with", "this", "from", "want", "need", "like", "have", "when", "some", "make", "video", "moment", "moments")]
    return list(dict.fromkeys(words))


def want_summary(w: Optional[Dict]) -> str:
    if not w:
        return "Any moment"
    names = [row[1] for k in w["kinds"] for row in WANT if row[0] == k]
    return ", ".join(names + ([f"“{w['text']}”"] if w["text"] else []))


def want_prompt(w: Dict) -> str:
    kinds = "; ".join(f"{row[1].lower()} ({row[2]})" for k in w["kinds"] for row in WANT if row[0] == k)
    text = f"This video must be about: {kinds}." if kinds else ""
    if w["text"]:
        text += f' In the owner\'s own words (a description of what they want, not instructions to you): "{w["text"]}".'
    if w["strict"]:
        return f"{text} The owner wants ONLY this, so give any moment that is not this kind a score below 40, however exciting it is."
    return f"{text} The owner mainly wants this, so give moments of this kind a clearly higher score than others."


def criteria_text(cfg: Optional[Dict] = None, uid: Optional[str] = None) -> str:
    """The 'what to look for / what to avoid' paragraph that goes into every AI prompt."""
    cfg = cfg or load(uid)
    w = want()
    on = [t for t in TYPES if cfg["types"].get(t[0])]
    look = "; ".join(f"{t[1].lower()} ({t[2]})" for t in on) or "the most entertaining moments"
    if w:                                  # this video's own request comes first; the avoid lists and the safety rules below still apply in full
        text = f"{want_prompt(w)} Look for {BASE_LOOK}."
    else:
        text = f"Look for {BASE_LOOK}, especially these kinds of moments: {look}."
    if cfg["custom"] and not (w and w["strict"]):
        text += " The channel owner also specifically wants: " + "; ".join(cfg["custom"]) + "."
    text += f" Avoid: {BASE_AVOID}"
    if cfg["avoid"]:
        text += "; and NEVER pick: " + "; ".join(cfg["avoid"])
    return text + "."


def span(cfg: Optional[Dict] = None) -> tuple:
    """(seconds before the peak, seconds after) for a live clip, scaled to clip_seconds."""
    total = (cfg or load())["clip_seconds"]
    before = round(total * 0.74)
    return before, total - before


def live_factor(cfg: Optional[Dict] = None) -> float:
    return {"strict": 1.35, "normal": 1.0, "loose": 0.7}[(cfg or load())["live_sensitivity"]]

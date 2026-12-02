"""Checks for faceless channels: is this topic safe to plan, is this script safe and good enough to turn into a video, and is the channel varied enough not to look mass-produced.

Two layers, and the code layer always wins:
  * code rules (no AI): blocked subjects, links and handles, empty promises (guaranteed, cure, risk-free ...), sensitive subjects (health, money, law, news), length, shouting,
    repeated sentences, and for the channel as a whole: runs of the same format, near-identical titles, the same opening words again and again;
  * an AI review (a second opinion): is it safe for all ages, how good is the writing, how risky are its facts, and, when the topic has a source, does the script say
    anything the source notes do not. The AI can only ADD problems. If the AI cannot be reached the result says so, and a sensitive plan or an "automatic" plan then holds the video.
"""
import json
import re
from typing import Dict, List, Optional

PROMISE = re.compile(r"\b(guarantee[sd]?|cures?d?|miracle|get rich|risk[- ]free|100% (?:safe|effective|proven)|doctors hate|secret (?:they|that)|you must (?:buy|invest))\b", re.I)
URL = re.compile(r"https?://\S+|www\.\S+|@\w{3,}|#\w{3,}", re.I)
SENSITIVE = [("health", r"health|medic|disease|cure\b|treatment|therap|diet\b|weight loss|supplement|vaccin|covid|cancer|symptom"),
             ("money", r"invest|stock|crypto|bitcoin|trading|forex|loan|\btax|insurance|financ|get rich|passive income"),
             ("law", r"\blegal|\blaw\b|lawyer|court|sue\b|immigration"),
             ("news and politics", r"\bnews|breaking|politic|election|government|\bwar\b|conflict|terror")]
FACTUAL = ("facts", "explainer", "tips")


def sensitive_reason(text: str) -> str:
    t = (text or "").lower()
    return next((name for name, rx in SENSITIVE if re.search(rx, t)), "")


def topic_issues(plan: Dict, title: str, angle: str, fmt: str, verified: bool) -> List[str]:
    """Why a topic should not be approved by the studio on its own (empty when it can). Code only."""
    from app.engine import story_script as SS
    text = f"{title} {angle}"
    out = []
    if SS.BAD.search(text):
        out.append("It touches a subject that is not allowed.")
    why = sensitive_reason(text)
    if why and not plan.get("sensitive"):
        out.append(f"It is about {why}: a person should decide.")
    if PROMISE.search(text):
        out.append("It makes a big promise (guaranteed, cure, risk-free ...).")
    if URL.search(text):
        out.append("It contains a link or a handle.")
    if fmt in FACTUAL and not verified:
        out.append("A factual topic with no source page: a person should decide.")
    return out


def script_issues(plan: Dict, text: str) -> List[str]:
    """Problems found by rules in a written script. Empty when there is none."""
    from app.engine import story_script as SS
    out = []
    words = text.split()
    if len(words) < 60:
        out.append("The script is very short.")
    if len(words) > 330:
        out.append("The script is too long for a Short.")
    if SS.BAD.search(text):
        out.append("It touches a subject that is not allowed.")
    if PROMISE.search(text):
        out.append("It makes a big promise (guaranteed, cure, risk-free ...).")
    if URL.search(text):
        out.append("It contains a link, a handle or a hashtag.")
    letters = [c for c in text if c.isalpha()]
    if letters and sum(1 for c in letters if c.isupper()) / len(letters) > 0.3:
        out.append("It is written in capital letters.")
    sents = [re.sub(r"\W+", " ", s).strip().lower() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.split()) > 3]
    if len(sents) != len(set(sents)):
        out.append("A sentence is repeated.")
    return out


def _json(text: str) -> Dict:
    a, b = (text or "").find("{"), (text or "").rfind("}")
    try:
        d = json.loads(text[a:b + 1]) if 0 <= a < b else {}
    except ValueError:
        d = {}
    return d if isinstance(d, dict) else {}


def ai_review(plan: Dict, topic: Dict, text: str) -> Optional[Dict]:
    """The AI's second opinion on a script: {safe, quality, risk, unsupported, issues}. None when the AI cannot be reached."""
    notes = " | ".join(x.get("note") or "" for x in (topic.get("sources") or []) if x.get("note"))
    prompt = (f'You review the narration of a faceless YouTube Short for a channel about "{plan.get("niche")}". Be strict and honest.\n\nNARRATION:\n{text}\n\n'
              + (f"SOURCE NOTES (the only facts the narration may rely on): {notes}\n\n" if notes else "")
              + 'Reply with ONE JSON object: {"safe": true or false (suitable for all ages: no hate, no harm, no sexual content, no advice that could hurt anyone), '
                '"quality": 1 to 10 (clear, engaging, easy to follow aloud), "risk": "low" or "medium" or "high" (how likely it is to contain a wrong or unprovable fact), '
                '"unsupported": ["each claim that the source notes do not support; empty if there are no notes or all claims are supported"], "issues": ["short problems you see, empty if none"]}')
    try:
        from app.engine import llm
        d = _json(llm.generate("faceless-check", prompt, json_mode=True, timeout=90))
    except Exception:
        return None
    if not d:
        return None
    try:
        q = int(d.get("quality"))
    except (TypeError, ValueError):
        return None                                    # an answer with no usable rating is not a review: same as the AI being unreachable
    if not 1 <= q <= 10:
        return None
    risk = str(d.get("risk") or "").lower()
    clean = lambda v: [" ".join(str(x).split())[:160] for x in (v if isinstance(v, list) else []) if str(x).strip()][:5]
    return {"safe": d.get("safe") is not False, "quality": q, "risk": risk if risk in ("low", "medium", "high") else "medium", "unsupported": clean(d.get("unsupported")), "issues": clean(d.get("issues"))}


def check_script(plan: Dict, topic: Dict, text: str, level: str) -> Dict:
    """The verdict for a script: {ok, reasons, quality, risk, ai (was the AI reached), warnings}. `level` is the plan's control level."""
    reasons = script_issues(plan, text)
    warnings: List[str] = []
    ai = ai_review(plan, topic, text)
    quality, risk = None, None
    if ai is None:
        if plan.get("sensitive") or level == "auto":
            reasons.append("The AI check could not be reached, so a person must read it.")
        else:
            warnings.append("The AI check could not be reached: only the rules were checked.")
    else:
        quality, risk = ai["quality"], ai["risk"]
        if not ai["safe"]:
            reasons.append("The AI review says it is not safe for all ages.")
        if quality and quality < 6:
            reasons.append(f"The AI rates the writing {quality} out of 10.")
        if risk == "high":
            reasons.append("The AI says it is likely to contain a wrong or unprovable fact.")
        if ai["unsupported"]:
            reasons.append("It says things the source does not: " + "; ".join(ai["unsupported"][:2]))
        if plan.get("sensitive") and risk != "low":
            reasons.append("A sensitive subject must be rated low risk.")
        warnings += ai["issues"][:2]
    return {"ok": not reasons, "reasons": reasons[:6], "warnings": warnings[:3], "quality": quality, "risk": risk, "ai": ai is not None}


# ------------------------------------------------------------------ is the channel varied enough?
def variety(plan: Dict, topics: List[Dict]) -> Dict:
    """How varied the channel's recent videos are, from 0 to 100, with plain warnings. YouTube can stop paying channels that post many near-identical AI videos."""
    from app.services import faceless_service as fs
    recent = [t for t in topics if t.get("status") in ("done", "making", "approved", "script_ready") ][-12:]
    warn, score = [], 100
    if len(recent) < 3:
        return {"score": None, "level": "new", "warnings": [], "note": "Not enough videos yet to judge the variety."}
    fmts = [t.get("format") or plan.get("format") for t in recent]
    run = best = 1
    for a, b in zip(fmts, fmts[1:]):
        run = run + 1 if a == b else 1
        best = max(best, run)
    if best >= 3 and len(set(plan.get("formats") or [])) > 1:
        warn.append(f"{best} videos of the same kind in a row."); score -= 15 * (best - 2)
    elif len(set(fmts)) == 1 and len(recent) >= 5:
        warn.append("Every recent video is the same kind. Mix in another format."); score -= 20
    sim = 0
    for i, a in enumerate(recent):
        for b in recent[i + 1:]:
            if not (a.get("series_id") and a.get("series_id") == b.get("series_id")) and fs.similar(a.get("title") or "", b.get("title") or ""):
                sim += 1
    if sim:
        warn.append(f"{sim} pair{'s' if sim != 1 else ''} of titles say nearly the same thing."); score -= min(40, 15 * sim)
    openers = [" ".join(re.findall(r"[a-z']+", (t.get("hook") or t.get("title") or "").lower())[:3]) for t in recent]
    top = max((openers.count(o) for o in set(openers) if o), default=0)
    if top >= 3 and top / len(recent) >= 0.4:
        warn.append("Many videos start with the same words."); score -= 15
    unsourced = sum(1 for t in recent if (t.get("format") or plan.get("format")) in FACTUAL and not t.get("verified"))
    if unsourced / len(recent) > 0.5:
        warn.append("Most factual videos have no source page."); score -= 10
    score = max(0, score)
    return {"score": score, "level": "good" if score >= 80 else "ok" if score >= 55 else "low", "warnings": warn[:4], "note": ""}

"""Service (the business logic): faceless YouTube channels (BETA).

A *channel plan* is one niche (any topic: space facts, cooking tips, scary stories ...) and one kind of video. The AI suggests video topics, the person approves them,
and each approved topic is made by the studio's story-video pipeline: the AI writes a short script, the pipeline cuts it into scenes, draws the pictures, adds a
narrator, captions and music, and renders a vertical Short. The finished video lands where story videos land (My videos / Edit projects); it is published through the
usual flow (Unlisted first, you approve). In this beta:
  * it is switched on for the owner only (the owner can open it to everybody),
  * every video needs an approved topic (a human decision), and nothing publishes by itself,
  * "make the next approved topic by itself" is optional, slow (the plan's videos per week) and never available for sensitive niches (health, money, law, news ...),
  * every video is a labelled-as-AI video made from AI pictures: no stock footage and no reused clips.
"""
import json
import math
import re
from datetime import timedelta
from typing import Dict, List, Optional

from app.models import ChannelPlan, PlanTopic, StoryJob, System, User, now, oid
from app.services import token_service as tokens

DOC = "faceless"
MAX_PLANS = 5
MAX_OPEN_TOPICS = 30
FORMATS = {
    "facts": ("Amazing facts", "history", "A hook, then 3 to 5 short true facts, then a surprising last line."),
    "story": ("Short stories", "", "A short original story with a twist (you choose the genre)."),
    "explainer": ("Explainers", "history", "One thing explained simply: what it is, why it matters, one surprising detail."),
    "tips": ("Tips and how-to", "motivation", "A hook, then 3 to 5 practical, safe tips."),
}
TONES = {"friendly": "warm and friendly", "dramatic": "dramatic and gripping", "funny": "light and funny", "calm": "calm and clear"}
GENRES = ("scary", "what_if", "mystery", "funny", "motivation", "history")
SENSITIVE = [("health", r"health|medic|disease|cure\b|treatment|therap|diet\b|weight loss|supplement|vaccin|covid|cancer|symptom"),
             ("money", r"invest|stock|crypto|bitcoin|trading|forex|loan|\btax|insurance|financ|get rich|passive income"),
             ("law", r"\blegal|\blaw\b|lawyer|court|sue\b|immigration"),
             ("news and politics", r"\bnews|breaking|politic|election|government|\bwar\b|conflict|terror")]


# ------------------------------------------------------------------ the beta switch
def mode() -> str:
    m = str((System.find_one(id=DOC) or {}).get("mode") or "owner")
    return m if m in ("owner", "all") else "owner"


def set_mode(m: str) -> str:
    if m not in ("owner", "all"):
        raise ValueError("Choose who can use it: only you, or everybody.")
    System.set_fields(DOC, {"mode": m}, upsert=True)
    return mode()


def allowed(user: Optional[Dict]) -> bool:
    return bool(user) and (user.get("role") == "owner" or mode() == "all")


# ------------------------------------------------------------------ plans
def sensitive_reason(text: str) -> str:
    t = (text or "").lower()
    return next((name for name, rx in SENSITIVE if re.search(rx, t)), "")


def _iso(dt) -> Optional[str]:
    return dt.replace(tzinfo=None).isoformat() + "Z" if dt else None


def counts(pid: str) -> Dict[str, int]:
    c = PlanTopic.count_by("status", plan_id=str(pid))
    return {k: int(c.get(k, 0)) for k in ("proposed", "approved", "rejected", "making", "done", "failed")}


def plan_view(p: Dict) -> Dict:
    return {"id": str(p["_id"]), "name": p.get("name"), "niche": p.get("niche"), "format": p.get("format"), "genre": p.get("genre") or "", "tone": p.get("tone"), "style": p.get("style"), "voice": p.get("voice") or "",
            "language": p.get("language") or "en", "seconds": int(p.get("seconds") or 40), "per_week": int(p.get("per_week") or 2), "auto_make": bool(p.get("auto_make")), "status": p.get("status") or "active",
            "sensitive": p.get("sensitive") or "", "counts": counts(str(p["_id"])), "last_made_at": _iso(p.get("last_made_at")), "created_at": _iso(p.get("created_at"))}


def _plan_fields(d: Dict, partial: bool = False) -> Dict:
    from app.engine import story_script as SS
    out: Dict = {}
    if "name" in d or not partial:
        name = " ".join(str(d.get("name") or "").split())[:50]
        if len(name) < 2:
            raise ValueError("Give the channel plan a name.")
        out["name"] = name
    if "niche" in d or not partial:
        niche = " ".join(str(d.get("niche") or "").split())[:80]
        if len(niche) < 3:
            raise ValueError("Say what the channel is about, for example 'space facts' or 'cooking tips'.")
        if SS.BAD.search(niche):
            raise ValueError("That subject is not allowed (it must be safe for a general audience).")
        out["niche"] = niche
        out["sensitive"] = sensitive_reason(niche)
    if "format" in d or not partial:
        f = str(d.get("format") or "facts")
        if f not in FORMATS:
            raise ValueError("Choose one of the video formats.")
        out["format"] = f
    if "genre" in d or not partial:
        g = str(d.get("genre") or "")
        out["genre"] = g if g in GENRES else "history"
    if "tone" in d:
        out["tone"] = str(d["tone"]) if str(d["tone"]) in TONES else "friendly"
    if "style" in d:
        from app.engine import story_script
        out["style"] = str(d["style"]) if str(d["style"]) in story_script.STYLE_IDS else "cartoon3d"
    if "voice" in d:
        out["voice"] = re.sub(r"[^\w.\-]", "", str(d.get("voice") or ""))[:60]
    if "language" in d:
        out["language"] = re.sub(r"[^a-zA-Z\-]", "", str(d.get("language") or "en"))[:8] or "en"
    for k, lo, hi in (("seconds", 25, 60), ("per_week", 1, 7)):
        if k in d:
            try:
                v = int(d[k])
            except (TypeError, ValueError):
                raise ValueError(f"{k} must be a number")
            out[k] = max(lo, min(hi, v))
    if "status" in d:
        out["status"] = "paused" if d["status"] == "paused" else "active"
    if "auto_make" in d:
        out["auto_make"] = bool(d["auto_make"])
    return out


def create_plan(uid, d: Dict) -> Dict:
    if ChannelPlan.total(user_id=str(uid)) >= MAX_PLANS:
        raise ValueError(f"The beta allows {MAX_PLANS} channel plans for each person.")
    f = _plan_fields(d)
    if f.get("sensitive"):
        f["auto_make"] = False
    p = ChannelPlan(user_id=str(uid), created_at=now(), **f).save()
    return plan_view(ChannelPlan.find_one(id=p.id))


def get_plan(uid, pid: str) -> Dict:
    p = ChannelPlan.find_one(id=oid(pid), user_id=str(uid))
    if not p:
        raise LookupError("plan")
    return p


def update_plan(uid, pid: str, d: Dict) -> Dict:
    cur = get_plan(uid, pid)
    f = _plan_fields(d, partial=True)
    sens = f.get("sensitive", cur.get("sensitive") or "")
    if sens:
        f["auto_make"] = False                                   # a sensitive niche is never made by itself
    elif f.get("auto_make") and not cur.get("auto_make") and not PlanTopic.total(plan_id=pid, status="approved"):
        raise ValueError("Approve at least one topic first: automatic making takes the next approved topic.")
    if f:
        ChannelPlan.objects(id=cur["_id"]).update(**{f"set__{k}": v for k, v in f.items()})
    return plan_view(ChannelPlan.find_one(id=cur["_id"]))


def delete_plan(uid, pid: str) -> None:
    cur = get_plan(uid, pid)
    if PlanTopic.total(plan_id=pid, status="making"):
        raise ValueError("A video of this plan is being made. Wait for it to finish first.")
    PlanTopic.objects(plan_id=pid).delete()
    ChannelPlan.objects(id=cur["_id"]).delete()


# ------------------------------------------------------------------ topics
def _project_of(story_id: str) -> str:
    try:
        j = StoryJob.find_one(id=oid(story_id)) or {}
        return str((j.get("result") or {}).get("project_id") or "")
    except Exception:
        return ""


def _sync(t: Dict) -> Dict:
    """A topic that is being made follows its story job: done, or failed with the reason."""
    if t.get("status") == "making" and t.get("story_id"):
        j = StoryJob.find_one(id=oid(t["story_id"]))
        if j and j.get("status") == "done":
            PlanTopic.objects(id=t["_id"], status="making").update(set__status="done", set__made_at=now())
            t["status"] = "done"
        elif j and j.get("status") in ("error", "cancelled"):
            err = (j.get("error") or "The video was cancelled.")[:200]
            PlanTopic.objects(id=t["_id"], status="making").update(set__status="failed", set__error=err)
            t["status"], t["error"] = "failed", err
        elif not j:
            PlanTopic.objects(id=t["_id"], status="making").update(set__status="failed", set__error="The video could not be found.")
            t["status"], t["error"] = "failed", "The video could not be found."
    return t


def topic_view(t: Dict) -> Dict:
    return {"id": str(t["_id"]), "plan_id": t.get("plan_id"), "title": t.get("title"), "angle": t.get("angle") or "", "status": t.get("status"), "error": t.get("error") or "",
            "story_id": t.get("story_id") or "", "project_id": _project_of(t["story_id"]) if t.get("status") == "done" and t.get("story_id") else "", "created_at": _iso(t.get("created_at"))}


def list_topics(uid, pid: str) -> List[Dict]:
    get_plan(uid, pid)
    rows = [_sync(t) for t in PlanTopic.find_all(plan_id=pid, order=("created_at",), limit=300)]
    return [topic_view(t) for t in rows]


def _json(text: str) -> Dict:
    a, b = (text or "").find("{"), (text or "").rfind("}")
    try:
        d = json.loads(text[a:b + 1]) if 0 <= a < b else {}
    except ValueError:
        d = {}
    return d if isinstance(d, dict) else {}


def _line(v, n: int) -> str:
    s = re.sub(r"https?://\S+|www\.\S+|@\w+", "", str(v or ""))
    return " ".join(s.split())[:n].strip()


def propose(uid, pid: str, n: int = 8) -> Dict:
    """The AI suggests new video topics for the plan. Costs a few tokens (only when it worked)."""
    plan = get_plan(uid, pid)
    n = max(3, min(10, int(n or 8)))
    if PlanTopic.total(plan_id=pid, status="proposed") + n > MAX_OPEN_TOPICS:
        raise ValueError("You have a lot of topics waiting. Approve or reject some first.")
    why = tokens.small_shortfall(str(uid), "faceless_topics")
    if why:
        raise ValueError(why)
    existing = [t["title"] for t in PlanTopic.find_all(plan_id=pid, limit=200)]
    fmt = FORMATS.get(plan["format"], FORMATS["facts"])
    prompt = (f'You plan videos for a faceless YouTube Shorts channel. Niche: "{plan["niche"]}". Video format: {fmt[0]} ({fmt[2]}). Tone: {TONES.get(plan.get("tone"), "friendly")}. Language: {plan.get("language") or "en"}.\n'
              f"Videos already made or proposed (do not repeat them): {json.dumps(existing[-40:])}\n"
              f"Suggest {n} NEW, different video topics. Each must be specific (not generic), interesting to a wide audience, true or clearly fiction, safe for all ages, and possible to explain in about {plan.get('seconds') or 40} seconds. "
              "Never use real people's names, brands, or anything harmful or hateful.\n"
              'Reply with ONE JSON object: {"topics": [{"title": "a curiosity-driven video title, at most 70 characters", "angle": "one sentence: what the video says"}]}')
    from app.engine import llm
    try:
        text = llm.generate("story-ideas", prompt, json_mode=True, timeout=90)
    except RuntimeError as e:
        raise ValueError(f"The AI could not suggest topics now ({str(e)[:100]}). Try again in a moment, or add your own topic.")
    seen = {x.lower() for x in existing}
    made = []
    for it in (_json(text).get("topics") or [])[:n + 3]:
        if not isinstance(it, dict):
            continue
        title, angle = _line(it.get("title"), 70), _line(it.get("angle"), 160)
        if len(title) < 8 or title.lower() in seen:
            continue
        seen.add(title.lower())
        made.append(PlanTopic(plan_id=pid, user_id=str(uid), title=title, angle=angle, status="proposed", created_at=now()).save())
    if not made:
        raise ValueError("The AI did not give usable topics. Try again.")
    tokens.charge_action(str(uid), "faceless_topics", ref=pid)
    return {"added": len(made), "topics": list_topics(uid, pid)}


def add_topic(uid, pid: str, title: str, angle: str = "") -> Dict:
    plan = get_plan(uid, pid)
    title = _line(title, 70)
    if len(title) < 8:
        raise ValueError("Write the topic in a few words (at least 8 letters).")
    from app.engine import story_script as SS
    if SS.BAD.search(title + " " + angle):
        raise ValueError("That subject is not allowed (it must be safe for a general audience).")
    if PlanTopic.total(plan_id=pid, title=title):
        raise ValueError("You already have that topic.")
    t = PlanTopic(plan_id=str(plan["_id"]), user_id=str(uid), title=title, angle=_line(angle, 160), status="approved", created_at=now()).save()      # your own topic is already your decision
    return topic_view(PlanTopic.find_one(id=t.id))


def set_status(uid, tid: str, status: str) -> Dict:
    t = PlanTopic.find_one(id=oid(tid), user_id=str(uid))
    if not t:
        raise LookupError("topic")
    if status not in ("approved", "rejected", "proposed"):
        raise ValueError("Choose approved, rejected or proposed.")
    if t["status"] in ("making", "done"):
        raise ValueError("This video is already made or being made.")
    PlanTopic.objects(id=t["_id"]).update(set__status=status)
    return topic_view(PlanTopic.find_one(id=t["_id"]))


def delete_topic(uid, tid: str) -> None:
    t = PlanTopic.find_one(id=oid(tid), user_id=str(uid))
    if not t:
        raise LookupError("topic")
    if t["status"] == "making":
        raise ValueError("This video is being made.")
    PlanTopic.objects(id=t["_id"]).delete()


# ------------------------------------------------------------------ making a video
def write_text(plan: Dict, topic: Dict) -> Dict:
    """The AI writes the narration of one video: {"title", "text"}. Plain words, one flowing text the story pipeline cuts into scenes."""
    seconds = int(plan.get("seconds") or 40)
    words = int(seconds * 2.4)
    fmt = FORMATS.get(plan["format"], FORMATS["facts"])
    care = ("\nThis niche is sensitive: give only well-known, general information, never advice, never a promise or a cure, and end by saying to ask a professional."
            if plan.get("sensitive") else "")
    prompt = (f'Write the narration of a faceless YouTube Short (about {seconds} seconds, about {words} words, 80 to 1400 characters).\nNiche: "{plan["niche"]}". Format: {fmt[0]}: {fmt[2]} Tone: {TONES.get(plan.get("tone"), "friendly")}. Language: {plan.get("language") or "en"}.\n'
              f'Topic: "{topic["title"]}". What it says: {topic.get("angle") or topic["title"]}.\n'
              "Rules: start with a hook that makes people keep watching. Use at least 8 short, plain sentences, which read aloud well. Only state things that are well established; use 'about' or 'around' for numbers; never invent names, quotes or statistics. "
              "No real people's names, no brands, nothing hateful or harmful. No headings, no lists, no stage directions, no emojis: only the words the narrator says."
              f"{care}\nReply with ONE JSON object: " + '{"title": "the video title, at most 70 characters", "text": "the full narration"}')
    from app.engine import llm
    try:
        d = _json(llm.generate("story-script", prompt, json_mode=True, timeout=120))
    except RuntimeError as e:
        raise ValueError(f"The AI could not write the script now ({str(e)[:100]}).")
    text = re.sub(r"\s+", " ", str(d.get("text") or "")).strip()
    if len(text) < 80:
        raise ValueError("The AI did not write a usable script. Try again.")
    if len(text) > 2400:                                              # cut at a sentence end, never in the middle
        cut = text[:2400]
        end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
        text = cut[:end + 1] if end > 200 else cut
    return {"title": _line(d.get("title"), 70) or topic["title"], "text": text}


def make_topic(uid, tid: str) -> Dict:
    """Make the video of an approved topic with the story pipeline. The topic is marked as being made at once, and put back if anything fails before the video is queued."""
    t = PlanTopic.find_one(id=oid(tid), user_id=str(uid))
    if not t:
        raise LookupError("topic")
    plan = get_plan(uid, t["plan_id"])
    prev = t["status"]
    if prev not in ("approved", "failed"):
        raise ValueError("Approve this topic first." if prev == "proposed" else "This topic cannot be made now.")
    if not PlanTopic.objects(id=t["_id"], status=prev).update_one(set__status="making", set__error=""):
        raise ValueError("This topic is already being made.")
    try:
        from app.engine import story_script as SS
        from app.services import story_service as story
        genre = (plan.get("genre") or "mystery") if plan["format"] == "story" else FORMATS.get(plan["format"], ("", "history"))[1]
        text = write_text(plan, t)
        res = story.make_script(str(uid), genre, "", own_text=text["text"], seconds=int(plan.get("seconds") or 40), style_id=plan.get("style") or "cartoon3d")
        script = res["script"]
        script["title"] = text["title"][:90]
        job = story.start(str(uid), script, provider="motion", voice=plan.get("voice") or "", finish="render", captions=True, music=True)
    except Exception as e:
        PlanTopic.objects(id=t["_id"]).update(set__status=prev, set__error=(str(e) if isinstance(e, (ValueError, RuntimeError)) else f"{type(e).__name__}: {str(e)}")[:250])
        raise
    PlanTopic.objects(id=t["_id"]).update(set__story_id=str(job["id"]), set__title=text["title"][:70] or t["title"])
    ChannelPlan.objects(id=plan["_id"]).update(set__last_made_at=now())
    return topic_view(PlanTopic.find_one(id=t["_id"]))


# ------------------------------------------------------------------ making by itself (slow, optional, never for sensitive niches)
def auto_tick() -> int:
    """Run now and then (the maintenance worker). Makes the next approved topic of a plan that is due. Returns how many videos were started."""
    from app.services import notification_service as notes
    started = 0
    for plan in ChannelPlan.objects(auto_make=True, status="active"):
        try:
            uid = str(plan.user_id)
            user = User.find_one(id=oid(uid))
            if not allowed(user) or plan.sensitive:
                continue
            gap = timedelta(days=7.0 / max(1, int(plan.per_week or 1)))
            if plan.last_made_at and now() - plan.last_made_at < gap:
                continue
            for t in PlanTopic.find_all(plan_id=str(plan.id), status="making"):
                _sync(t)                                              # a video that finished or failed since the last tick is not "being made" any more
            if PlanTopic.total(plan_id=str(plan.id), status="making"):
                continue
            nxt = PlanTopic.find_all(plan_id=str(plan.id), status="approved", order=("created_at",), limit=1)
            if not nxt:
                notes.notify(uid, "story", f"'{plan.name}' has no approved topics", "Approve some topics so the next video can be made.", f"#/faceless/{plan.id}", "info", key=f"plan-empty-{plan.id}")
                continue
            try:
                make_topic(uid, str(nxt[0]["_id"]))
                started += 1
            except ValueError as e:
                if "already have a story" in str(e) or "very busy" in str(e):
                    continue                                          # try again at the next tick
                ChannelPlan.objects(id=plan.id).update(set__auto_make=False)      # something is wrong (tokens, limits ...): stop and say so
                notes.notify(uid, "story", f"Automatic making stopped for '{plan.name}'", str(e)[:200], f"#/faceless/{plan.id}", "warn")
        except Exception as e:
            print(f"[faceless] auto tick failed for {plan.id}: {type(e).__name__}: {str(e)[:120]}", flush=True)
    return started

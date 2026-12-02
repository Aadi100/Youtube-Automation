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
import secrets
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional

from app.models import ChannelPlan, PlanTopic, StoryJob, System, User, now, oid
from app.services import faceless_budget as budget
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
    return {k: int(c.get(k, 0)) for k in ("proposed", "approved", "rejected", "making", "done", "failed", "held", "script_ready")}


FACTUAL = ("facts", "explainer", "tips")


def _host(url) -> str:
    m = re.match(r"https?://([^/?#]+)", str(url or ""))
    return m.group(1).lower().removeprefix("www.") if m else ""


def research_view(p: Dict) -> Dict:
    r = p.get("research") or {}
    if not r:
        return {}
    ideas = [{"id": i.get("id"), "title": i.get("title"), "angle": i.get("angle") or "", "url": i.get("url"), "host": _host(i.get("url")), "note": i.get("note") or "", "used": bool(i.get("used"))} for i in (r.get("ideas") or [])]
    return {"at": r.get("at"), "who": r.get("who") or "", "summary": r.get("summary") or "", "themes": r.get("themes") or [], "pages": int(r.get("pages") or 0), "dropped": int(r.get("dropped") or 0),
            "ideas": ideas, "free": sum(1 for i in ideas if not i["used"])}


def _next_slot(pid: str) -> Optional[str]:
    t = PlanTopic.find_all(plan_id=pid, status__in=["approved", "proposed"], slot__gte=now() - timedelta(days=1), order=("slot",), limit=1)
    return _day(t[0].get("slot")) if t else None


def plan_view(p: Dict) -> Dict:
    return {"id": str(p["_id"]), "name": p.get("name"), "niche": p.get("niche"), "format": p.get("format"), "genre": p.get("genre") or "", "tone": p.get("tone"), "style": p.get("style"), "voice": p.get("voice") or "",
            "language": p.get("language") or "en", "seconds": int(p.get("seconds") or 40), "per_week": len(plan_days(p)), "formats": [f for f in (p.get("formats") or []) if f in FORMATS] or [p.get("format") or "facts"], "days": plan_days(p),
            "next_slot": _next_slot(str(p["_id"])), "control": p.get("control") or "topics", "weekly_budget": int(p.get("weekly_budget") or 0), "pause_on_bad": bool(p.get("pause_on_bad", True)), "research": research_view(p), "research_state": dict(p.get("research_state") or {}), "auto_make": bool(p.get("auto_make")), "status": p.get("status") or "active",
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
    if "formats" in d:
        fl = [f for f in dict.fromkeys(str(x) for x in (d.get("formats") or [])) if f in FORMATS][:4]
        if not fl:
            raise ValueError("Choose at least one kind of video.")
        out["formats"], out["format"] = fl, fl[0]
    if "days" in d:
        dl = sorted({int(x) for x in (d.get("days") or []) if str(x).isdigit() and 0 <= int(x) <= 6})
        if not dl:
            raise ValueError("Choose at least one day of the week.")
        out["days"], out["per_week"] = dl, len(dl)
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
    if "weekly_budget" in d:
        try:
            out["weekly_budget"] = max(0, min(100000, int(float(d["weekly_budget"] or 0))))
        except (TypeError, ValueError):
            raise ValueError("The weekly budget must be a number of tokens (0 means no limit).")
    if "pause_on_bad" in d:
        out["pause_on_bad"] = bool(d["pause_on_bad"])
    if "control" in d:
        out["control"] = str(d["control"]) if str(d["control"]) in ("careful", "topics", "auto") else "topics"
    if "status" in d:
        out["status"] = "paused" if d["status"] == "paused" else "active"
    if "auto_make" in d:
        out["auto_make"] = bool(d["auto_make"])
    return out


def create_plan(uid, d: Dict) -> Dict:
    if ChannelPlan.total(user_id=str(uid)) >= MAX_PLANS:
        raise ValueError(f"The beta allows {MAX_PLANS} channel plans for each person.")
    f = _plan_fields(d)
    f.setdefault("formats", [f.get("format") or "facts"])
    if f.get("sensitive"):
        f["auto_make"] = False
        f["control"] = "careful"                                   # a sensitive subject is always read by a person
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
        f["control"] = "careful"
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
        try:
            j = StoryJob.find_one(id=oid(t["story_id"]))
        except ValueError:
            j = None                                              # a damaged id: the video cannot be found
        if j and j.get("status") == "done":
            PlanTopic.objects(id=t["_id"], status="making").update(set__status="done", set__made_at=now())
            t["status"] = "done"
        elif j and j.get("status") in ("error", "cancelled"):
            err = (j.get("error") or "The video was cancelled.")[:200]
            PlanTopic.objects(id=t["_id"], status="making").update(set__status="failed", set__error=err)
            budget.forget_video(t.get("plan_id"), str(t["_id"]))     # the tokens of a video that did not finish were given back
            t["status"], t["error"] = "failed", err
        elif not j:
            PlanTopic.objects(id=t["_id"], status="making").update(set__status="failed", set__error="The video could not be found.")
            budget.forget_video(t.get("plan_id"), str(t["_id"]))
            t["status"], t["error"] = "failed", "The video could not be found."
    return t


def topic_view(t: Dict) -> Dict:
    return {"id": str(t["_id"]), "plan_id": t.get("plan_id"), "title": t.get("title"), "angle": t.get("angle") or "", "status": t.get("status"), "error": t.get("error") or "",
            "slot": _day(t.get("slot")), "series": ({"id": t.get("series_id"), "title": t.get("series_title") or "", "part": int(t.get("part") or 0), "parts": int(t.get("parts") or 0)} if t.get("series_id") else None),
            "sources": [{"url": x.get("url"), "note": x.get("note") or "", "host": _host(x.get("url"))} for x in (t.get("sources") or [])], "verified": bool(t.get("verified")),
            "format": t.get("format") or "", "hook": t.get("hook") or "", "thumb_idea": t.get("thumb_idea") or "",
            "checks": ({k: t["checks"].get(k) for k in ("ok", "reasons", "warnings", "quality", "risk", "ai")} if t.get("checks") else None),
            "script": ({"title": t.get("script_title") or "", "text": t.get("script_text") or ""} if t.get("status") in ("script_ready", "held") else None),
            "story_id": t.get("story_id") or "", "project_id": _project_of(t["story_id"]) if t.get("status") == "done" and t.get("story_id") else "", "created_at": _iso(t.get("created_at"))}


def list_topics(uid, pid: str) -> List[Dict]:
    get_plan(uid, pid)
    rows = [_sync(t) for t in PlanTopic.find_all(plan_id=pid, order=("created_at",), limit=300)]
    rows.sort(key=lambda t: (t.get("slot") is None, t.get("slot") or now(), t.get("created_at") or now()))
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


_STOP = {"the", "and", "are", "why", "how", "what", "does", "you", "your", "for", "with", "that", "this", "its", "from", "was", "has", "have", "can", "will", "part", "when", "where", "who", "about"}


def _words(t: str) -> set:
    ws = (w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in re.findall(r"[a-z0-9]+", str(t or "").lower()))      # spin / spins are the same word
    return {w for w in ws if len(w) > 2 and w not in _STOP}


def similar(a: str, b: str) -> bool:
    """Do two video titles say nearly the same thing? (shared important words, no AI)"""
    x, y = _words(a), _words(b)
    return bool(x and y) and len(x & y) / len(x | y) >= 0.6


DEFAULT_DAYS = {1: [2], 2: [1, 4], 3: [0, 2, 4], 4: [0, 2, 3, 5], 5: [0, 1, 2, 3, 4], 6: [0, 1, 2, 3, 4, 5], 7: [0, 1, 2, 3, 4, 5, 6]}


def plan_days(plan: Dict) -> List[int]:
    d = sorted({int(x) for x in (plan.get("days") or []) if 0 <= int(x) <= 6})
    return d or DEFAULT_DAYS.get(max(1, min(7, int(plan.get("per_week") or 2))), [1, 4])


def _day(d) -> Optional[str]:
    return d.strftime("%Y-%m-%d") if d else None


def _formats_of(plan: Dict) -> List[str]:
    return [f for f in (plan.get("formats") or []) if f in FORMATS] or [plan.get("format") or "facts"]


def _fmt_line(plan: Dict) -> str:
    return "; ".join(f'{f} = {FORMATS[f][0]} ({FORMATS[f][2]})' for f in _formats_of(plan))


def _repeat_of(title: str, others: List[Dict], series_id: str = "") -> bool:
    """Is this title (nearly) the same as a topic already in the plan? Parts of the same series do not count against each other."""
    return any(similar(title, o.get("title") or "") for o in others if not (series_id and o.get("series_id") == series_id))


def _item_fields(it: Dict, plan: Dict) -> Optional[Dict]:
    title, angle = _line(it.get("title"), 70), _line(it.get("angle"), 160)
    if len(title) < 8:
        return None
    fmt = str(it.get("format") or "")
    return {"title": title, "angle": angle, "hook": _line(it.get("hook"), 120), "thumb_idea": _line(it.get("thumb_idea"), 40).upper(),
            "format": fmt if fmt in _formats_of(plan) else _formats_of(plan)[0]}


def propose(uid, pid: str, n: int = 8) -> Dict:
    """The AI suggests new video topics for the plan (with a hook and thumbnail words for each). Costs a few tokens (only when it worked)."""
    plan = get_plan(uid, pid)
    n = max(3, min(10, int(n or 8)))
    if PlanTopic.total(plan_id=pid, status="proposed") + n > MAX_OPEN_TOPICS:
        raise ValueError("You have a lot of topics waiting. Approve or reject some first.")
    why = tokens.small_shortfall(str(uid), "faceless_topics")
    if why:
        raise ValueError(why)
    others = PlanTopic.find_all(plan_id=pid, limit=300)
    existing = [t["title"] for t in others]
    learned = _learned(uid, pid, plan)
    prompt = (f'You plan videos for a faceless YouTube Shorts channel. Niche: "{plan["niche"]}". Video formats you may use: {_fmt_line(plan)}. Tone: {TONES.get(plan.get("tone"), "friendly")}. Language: {plan.get("language") or "en"}.\n'
              f"Videos already made or proposed (do not repeat them or say the same thing in other words): {json.dumps(existing[-40:])}\n" + learned +
              f"Suggest {n} NEW, different video topics, mixing the formats. Each must be specific (not generic), interesting to a wide audience, true or clearly fiction, safe for all ages, and possible to explain in about {plan.get('seconds') or 40} seconds. "
              "Never use real people's names, brands, or anything harmful or hateful.\n"
              'Reply with ONE JSON object: {"topics": [{"title": "a curiosity-driven video title, at most 70 characters", "angle": "one sentence: what the video says", "format": "one of the format ids", '
              '"hook": "the first spoken line, at most 14 words, that makes people keep watching", "thumb_idea": "2 to 4 words for the thumbnail"}]}')
    from app.engine import llm
    try:
        text = llm.generate("story-ideas", prompt, json_mode=True, timeout=90)
    except RuntimeError as e:
        raise ValueError(f"The AI could not suggest topics now ({str(e)[:100]}). Try again in a moment, or add your own topic.")
    made, pool = [], list(others)
    for it in (_json(text).get("topics") or [])[:n + 3]:
        f = _item_fields(it, plan) if isinstance(it, dict) else None
        if not f or _repeat_of(f["title"], pool):
            continue
        t = PlanTopic(plan_id=pid, user_id=str(uid), status="proposed", created_at=now(), **f).save()
        made.append(t)
        pool.append({"title": f["title"]})
    if not made:
        raise ValueError("The AI did not give usable topics. Try again.")
    tokens.charge_action(str(uid), "faceless_topics", ref=pid)
    budget.record(pid, uid, "topics", budget.price("faceless_topics"), "propose")
    auto = _auto_approve(plan, made)
    return {"added": len(made), "auto_approved": auto, "learned": bool(learned), "topics": list_topics(uid, pid)}


# ------------------------------------------------------------------ the calendar
def _free_days(plan: Dict, weeks: int, taken: set) -> List[date]:
    """The next days (from tomorrow) the plan wants a video on, without the days that already have one."""
    want, out = set(plan_days(plan)), []
    d = datetime.now(timezone.utc).date() + timedelta(days=1)
    for _ in range(weeks * 7):
        if d.weekday() in want and d not in taken:
            out.append(d)
        d += timedelta(days=1)
    return out


def calendar(uid, pid: str, weeks: int = 4, use_research: bool = False) -> Dict:
    """Fill the next weeks with dated topics: formats take turns, some topics are grouped into series, every topic has a hook and thumbnail words. Costs like one batch of topics."""
    plan = get_plan(uid, pid)
    weeks = max(1, min(6, int(weeks or 4)))
    others = PlanTopic.find_all(plan_id=pid, limit=300)
    taken = {t["slot"].date() for t in others if t.get("slot") and t.get("status") not in ("rejected",)}
    days = _free_days(plan, weeks, taken)
    if not days:
        raise ValueError("The calendar is already full for these weeks.")
    if PlanTopic.total(plan_id=pid, status="proposed") + len(days) > MAX_OPEN_TOPICS + 10:
        raise ValueError("You have a lot of topics waiting. Approve or reject some first.")
    why = tokens.small_shortfall(str(uid), "faceless_topics")
    if why:
        raise ValueError(why)
    bank = {i["id"]: i for i in ((plan.get("research") or {}).get("ideas") or []) if not i.get("used")} if use_research else {}
    if use_research and not bank:
        raise ValueError("There are no researched ideas left. Run the research first (Research tab).")
    fl = _formats_of(plan)
    offset = len(others)
    learned = _learned(uid, pid, plan)
    slots = [{"n": i + 1, "date": d.isoformat(), "format": fl[(offset + i) % len(fl)]} for i, d in enumerate(days)]
    prompt = (f'You plan a content calendar for a faceless YouTube Shorts channel. Niche: "{plan["niche"]}". Formats: {_fmt_line(plan)}. Tone: {TONES.get(plan.get("tone"), "friendly")}. Language: {plan.get("language") or "en"}.\n'
              f'Videos already made or planned (never repeat them or say the same thing in other words): {json.dumps([t["title"] for t in others][-40:])}\n' + learned +
              f"Plan one video for EACH of these slots, using the format given for the slot (so the channel stays varied): {json.dumps(slots)}\n"
              f"Where it fits the niche, group 2 to 4 consecutive slots into a SERIES (give every item of the series the same \"series\" title and its \"part\" number, 1, 2, 3...). Not everything must be a series. "
              f"Each video must be specific, interesting to a wide audience, true or clearly fiction, safe for all ages, and possible to explain in about {plan.get('seconds') or 40} seconds. "
              "Never use real people's names, brands, or anything harmful or hateful.\n"
              + (("RESEARCHED IDEAS (each is backed by a real page): " + json.dumps([{"id": i["id"], "title": i["title"], "angle": i.get("angle") or ""} for i in bank.values()][:30]) + "\nEvery slot whose format is facts, explainer or tips MUST be based on one of these ideas: use each idea at most once, put its id in \"idea\", and write the title, hook and angle yourself without changing the facts. A story slot may be invented: leave \"idea\" empty there.\n") if use_research else "")
              + 'Reply with ONE JSON object: {"items": [{"n": the slot number, "idea": "the researched idea id, or empty", "title": "at most 70 characters, curiosity-driven", "angle": "one sentence: what the video says", "hook": "the first spoken line, at most 14 words", '
              '"thumb_idea": "2 to 4 words for the thumbnail", "series": "the series title or empty", "part": the part number or 0}]}')
    from app.engine import llm
    try:
        text = llm.generate("story-ideas", prompt, json_mode=True, timeout=120)
    except RuntimeError as e:
        raise ValueError(f"The AI could not plan the calendar now ({str(e)[:100]}). Try again in a moment.")
    items = {}
    for it in (_json(text).get("items") or []):
        try:
            n = int(it.get("n"))
        except (TypeError, ValueError, AttributeError):
            continue
        if 1 <= n <= len(slots) and n not in items and isinstance(it, dict):
            items[n] = it
    series: Dict[str, Dict] = {}                          # series title -> {id, parts: [slot numbers]}
    for n in sorted(items):
        st = _line(items[n].get("series"), 60)
        if st:
            series.setdefault(st.lower(), {"title": st, "id": secrets.token_hex(5), "ns": []})["ns"].append(n)
    made, pool, used_now = [], list(others), set()
    for n in sorted(items):
        sl = slots[n - 1]
        f = _item_fields({**items[n], "format": sl["format"]}, plan)
        if not f:
            continue
        src = {}
        if use_research:
            idea = bank.get(str(items[n].get("idea") or ""))
            if idea and idea["id"] in used_now:
                idea = None
            if sl["format"] in FACTUAL and not idea:
                continue                                   # a factual video with no researched source is not planned
            if idea:
                src = {"sources": [{"url": idea["url"], "note": idea.get("note") or ""}], "verified": True}
        s_info = next((v for v in series.values() if n in v["ns"]), None)
        sid = ""
        extra = {}
        if s_info and 2 <= len(s_info["ns"]) <= 4 and s_info["ns"] == list(range(s_info["ns"][0], s_info["ns"][0] + len(s_info["ns"]))):      # only a run of consecutive slots is a series
            extra = {"series_id": s_info["id"], "series_title": s_info["title"], "part": s_info["ns"].index(n) + 1, "parts": len(s_info["ns"])}
            sid = s_info["id"]
        if _repeat_of(f["title"], pool, sid):
            continue
        d = date.fromisoformat(sl["date"])
        t = PlanTopic(plan_id=pid, user_id=str(uid), status="proposed", created_at=now(), slot=datetime(d.year, d.month, d.day, tzinfo=timezone.utc), **f, **extra, **src).save()
        made.append(t)
        if src:
            used_now.add(str(items[n].get("idea")))
        pool.append({"title": f["title"], "series_id": sid})
    if not made:
        raise ValueError("The AI did not give a usable calendar. Try again.")
    if used_now:
        _mark_used(pid, used_now)
    tokens.charge_action(str(uid), "faceless_topics", ref=pid)
    budget.record(pid, uid, "topics", budget.price("faceless_topics"), "calendar")
    auto = _auto_approve(plan, made)
    return {"added": len(made), "auto_approved": auto, "learned": bool(learned), "series": len({t.series_id for t in made if t.series_id}), "sourced": len(used_now), "topics": list_topics(uid, pid)}


# ------------------------------------------------------------------ research with sources
def _mark_used(pid: str, idea_ids: set) -> None:
    p = ChannelPlan.find_one(id=oid(pid))
    r = dict((p or {}).get("research") or {})
    if not r:
        return
    r["ideas"] = [{**i, "used": bool(i.get("used")) or i.get("id") in idea_ids} for i in (r.get("ideas") or [])]
    ChannelPlan.objects(id=oid(pid)).update(set__research=r)


def start_research(uid, pid: str) -> Dict:
    """Search the web for what is trending in the niche and for ideas with a source page. Runs in the background (it can take a few minutes); the page asks the plan for its state."""
    plan = get_plan(uid, pid)
    st = plan.get("research_state") or {}
    if st.get("status") == "running" and datetime.now(timezone.utc).timestamp() - float(st.get("started") or 0) < 600:
        raise ValueError("A research is already running for this plan.")
    why = tokens.small_shortfall(str(uid), "faceless_research")
    if why:
        raise ValueError(why)
    ChannelPlan.objects(id=plan["_id"]).update(set__research_state={"status": "running", "started": datetime.now(timezone.utc).timestamp(), "error": ""})
    import threading
    threading.Thread(target=_run_research, args=(str(uid), pid), daemon=True).start()
    return {"status": "running"}


def _run_research(uid: str, pid: str) -> None:
    try:
        from app.engine import faceless_research
        plan = ChannelPlan.find_one(id=oid(pid))
        old = (plan.get("research") or {}).get("ideas") or []
        existing = [t["title"] for t in PlanTopic.find_all(plan_id=pid, limit=300)] + [i.get("title") or "" for i in old]
        res = faceless_research.research(plan, existing, similar)
        ideas = [i for i in old if not i.get("used")][:20] + [{**i, "id": secrets.token_hex(4), "used": False} for i in res["ideas"]]
        bank = {"at": _iso(now()), "who": res["who"], "summary": res["summary"], "themes": res["themes"], "pages": res["pages"], "dropped": res["dropped"], "ideas": ideas[:40]}
        ChannelPlan.objects(id=oid(pid)).update(set__research=bank, set__research_state={"status": "done", "error": ""})
        tokens.charge_action(uid, "faceless_research", ref=pid)             # a research that worked is paid for; a failed one is free
        budget.record(pid, uid, "research", budget.price("faceless_research"), "research")
    except Exception as e:
        msg = (str(e) if isinstance(e, (RuntimeError, ValueError)) else f"{type(e).__name__}: {str(e)}")[:300]
        ChannelPlan.objects(id=oid(pid)).update(set__research_state={"status": "error", "error": msg})


def use_idea(uid, pid: str, idea_id: str) -> Dict:
    """Turn one researched idea into an approved topic that keeps its source."""
    plan = get_plan(uid, pid)
    r = dict(plan.get("research") or {})
    idea = next((i for i in (r.get("ideas") or []) if i.get("id") == idea_id), None)
    if not idea:
        raise LookupError("idea")
    if idea.get("used"):
        raise ValueError("That idea is already a topic.")
    if _repeat_of(idea["title"], PlanTopic.find_all(plan_id=pid, limit=300)):
        raise ValueError("You already have a topic that says nearly the same thing.")
    fl = _formats_of(plan)
    fmt = next((f for f in fl if f in FACTUAL), fl[0])
    t = PlanTopic(plan_id=pid, user_id=str(uid), title=idea["title"], angle=idea.get("angle") or "", status="approved", format=fmt, created_at=now(),
                  sources=[{"url": idea["url"], "note": idea.get("note") or ""}], verified=True).save()
    _mark_used(pid, {idea_id})
    return topic_view(PlanTopic.find_one(id=t.id))


def drop_idea(uid, pid: str, idea_id: str) -> None:
    plan = get_plan(uid, pid)
    r = dict(plan.get("research") or {})
    n0 = len(r.get("ideas") or [])
    r["ideas"] = [i for i in (r.get("ideas") or []) if i.get("id") != idea_id]
    if len(r["ideas"]) == n0:
        raise LookupError("idea")
    ChannelPlan.objects(id=plan["_id"]).update(set__research=r)


def approve_all(uid, pid: str) -> Dict:
    get_plan(uid, pid)
    n = PlanTopic.objects(plan_id=pid, user_id=str(uid), status="proposed").update(set__status="approved")
    return {"approved": int(n), "topics": list_topics(uid, pid)}


def set_slot(uid, tid: str, day: str) -> Dict:
    t = PlanTopic.find_one(id=oid(tid), user_id=str(uid))
    if not t:
        raise LookupError("topic")
    if t["status"] in ("making", "done"):
        raise ValueError("This video is already made or being made.")
    if not day:
        PlanTopic.objects(id=t["_id"]).update(unset__slot=True)
    else:
        try:
            d = date.fromisoformat(str(day)[:10])
        except ValueError:
            raise ValueError("Choose a date.")
        if d < datetime.now(timezone.utc).date():
            raise ValueError("Choose today or a later day.")
        PlanTopic.objects(id=t["_id"]).update(set__slot=datetime(d.year, d.month, d.day, tzinfo=timezone.utc))
    return topic_view(PlanTopic.find_one(id=t["_id"]))


def add_topic(uid, pid: str, title: str, angle: str = "") -> Dict:
    plan = get_plan(uid, pid)
    title = _line(title, 70)
    if len(title) < 8:
        raise ValueError("Write the topic in a few words (at least 8 letters).")
    from app.engine import story_script as SS
    if SS.BAD.search(title + " " + angle):
        raise ValueError("That subject is not allowed (it must be safe for a general audience).")
    if PlanTopic.total(plan_id=pid, title=title) or _repeat_of(title, PlanTopic.find_all(plan_id=pid, limit=300)):
        raise ValueError("You already have a topic that says nearly the same thing.")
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
    fmt = FORMATS.get(topic.get("format") or plan["format"], FORMATS["facts"])
    series = (f' This is part {topic.get("part")} of {topic.get("parts")} of the series "{topic.get("series_title")}": ' + ("start with one short line that recalls the earlier part(s), " if int(topic.get("part") or 1) > 1 else "")
              + ("and end with a teaser for the next part." if int(topic.get("part") or 1) < int(topic.get("parts") or 1) else "and end by wrapping the series up.")) if topic.get("series_id") else ""
    hook = f' Open with this hook (you may polish the words): "{topic.get("hook")}".' if topic.get("hook") else ""
    notes = ("\nNOTES FROM THE SOURCE PAGE (use ONLY the facts in these notes and the topic line; do not add any other fact, number or name): " + " | ".join(x.get("note") or "" for x in (topic.get("sources") or []) if x.get("note"))) if topic.get("sources") else ""
    care = ("\nThis niche is sensitive: give only well-known, general information, never advice, never a promise or a cure, and end by saying to ask a professional."
            if plan.get("sensitive") else "")
    prompt = (f'Write the narration of a faceless YouTube Short (about {seconds} seconds, about {words} words, 80 to 1400 characters).\nNiche: "{plan["niche"]}". Format: {fmt[0]}: {fmt[2]} Tone: {TONES.get(plan.get("tone"), "friendly")}. Language: {plan.get("language") or "en"}.\n'
              f'Topic: "{topic["title"]}". What it says: {topic.get("angle") or topic["title"]}.{hook}{series}{notes}\n'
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


def _check(uid, plan: Dict, t: Dict, text: str) -> Dict:
    """Run the rules and the AI review on a script; the AI review costs a small price (only when it ran)."""
    from app.engine import faceless_checks as FC
    v = FC.check_script(plan, t, text, plan.get("control") or "topics")
    if v["ai"]:
        tokens.charge_action(str(uid), "faceless_check", ref=str(t["_id"]))
        budget.record(str(plan["_id"]), uid, "check", budget.price("faceless_check"), str(t["_id"]))
    v["at"] = _iso(now())
    return v


def _start_video(uid, plan: Dict, t: Dict, title: str, text: str) -> Dict:
    """Hand a script to the story pipeline (scenes, pictures, narrator, captions, music, render)."""
    from app.services import story_service as story
    budget.ensure_room(plan, budget.typical_video(str(plan["_id"]), plan))
    tf = t.get("format") or plan["format"]
    genre = (plan.get("genre") or "mystery") if tf == "story" else FORMATS.get(tf, ("", "history"))[1]
    res = story.make_script(str(uid), genre, "", own_text=text, seconds=int(plan.get("seconds") or 40), style_id=plan.get("style") or "cartoon3d")
    script = res["script"]
    script["title"] = title[:90]
    job = story.start(str(uid), script, provider="motion", voice=plan.get("voice") or "", finish="render", captions=True, music=True)
    PlanTopic.objects(id=t["_id"]).update(set__story_id=str(job["id"]), set__title=title[:70] or t["title"])
    ChannelPlan.objects(id=plan["_id"]).update(set__last_made_at=now())
    try:
        cost = float(story.estimate(script, "motion", False, 1, True, "render", True)["tokens"]) + budget.price("story_script")
    except Exception:
        cost = budget.typical_video(str(plan["_id"]), plan)
    budget.forget_video(str(plan["_id"]), str(t["_id"]))
    budget.record(str(plan["_id"]), uid, "video", cost, str(t["_id"]))
    budget.warn_if_close(uid, plan)
    return job


def _tell_check(uid, plan: Dict, t: Dict, outcome: str) -> None:
    try:
        from app.services import notification_service as notes
        what = "was held back by the checks" if outcome == "held" else "is waiting for you to read it"
        notes.notify(str(uid), "story", f"A video of '{plan['name']}' {what}", t["title"][:100], f"#/faceless/{plan['_id']}", "warn" if outcome == "held" else "info", key=f"fl-check-{t['_id']}")
    except Exception:
        pass


def _revert(t: Dict, prev: str, e: Exception) -> None:
    PlanTopic.objects(id=t["_id"]).update(set__status=prev, set__error=(str(e) if isinstance(e, (ValueError, RuntimeError)) else f"{type(e).__name__}: {str(e)}")[:250])


def make_topic(uid, tid: str) -> Dict:
    """Make the video of an approved topic. The script is written and CHECKED first: if the checks fail the topic is held for a person; if the plan wants every script read
    (control 'careful', or a sensitive niche) it waits as 'script ready'; otherwise the story pipeline starts. The topic is marked as being made at once and put back if anything fails."""
    t = PlanTopic.find_one(id=oid(tid), user_id=str(uid))
    if not t:
        raise LookupError("topic")
    plan = get_plan(uid, t["plan_id"])
    prev = t["status"]
    if prev not in ("approved", "failed"):
        raise ValueError("Approve this topic first." if prev == "proposed" else "This topic cannot be made now.")
    budget.ensure_room(plan, budget.typical_video(str(plan["_id"]), plan))      # before anything is paid for
    if not PlanTopic.objects(id=t["_id"], status=prev).update_one(set__status="making", set__error=""):
        raise ValueError("This topic is already being made.")
    try:
        text = write_text(plan, t)
        verdict = _check(uid, plan, t, text["text"])
        review = (plan.get("control") or "topics") == "careful" or bool(plan.get("sensitive"))
        if not verdict["ok"] or review:
            state = "held" if not verdict["ok"] else "script_ready"
            PlanTopic.objects(id=t["_id"]).update(set__status=state, set__script_title=text["title"], set__script_text=text["text"], set__checks=verdict, set__error="")
            _tell_check(uid, plan, t, "held" if state == "held" else "review")
            return topic_view(PlanTopic.find_one(id=t["_id"]))
        _start_video(uid, plan, t, text["title"], text["text"])
        PlanTopic.objects(id=t["_id"]).update(set__checks=verdict, set__script_title=text["title"], set__script_text=text["text"])
    except Exception as e:
        _revert(t, prev, e)
        raise
    return topic_view(PlanTopic.find_one(id=t["_id"]))


def approve_script(uid, tid: str, text: Optional[str] = None) -> Dict:
    """A person has read the script (and may have changed it): make the video. Also the way to make a held video anyway."""
    t = PlanTopic.find_one(id=oid(tid), user_id=str(uid))
    if not t:
        raise LookupError("topic")
    plan = get_plan(uid, t["plan_id"])
    prev = t["status"]
    if prev not in ("script_ready", "held"):
        raise ValueError("This topic is not waiting for your check.")
    body = re.sub(r"\s+", " ", str(text if text is not None else t.get("script_text") or "")).strip()
    if text is not None:
        from app.engine import faceless_checks as FC
        hard = [i for i in FC.script_issues(plan, body) if "not allowed" in i or "very short" in i or "link" in i]
        if hard:
            raise ValueError(hard[0] + " Change the script first.")
    if len(body) < 80:
        raise ValueError("The script is too short.")
    if not PlanTopic.objects(id=t["_id"], status=prev).update_one(set__status="making", set__error=""):
        raise ValueError("This topic changed. Reload the page.")
    try:
        _start_video(uid, plan, t, t.get("script_title") or t["title"], body)
        PlanTopic.objects(id=t["_id"]).update(set__script_text=body)
    except Exception as e:
        _revert(t, prev, e)
        raise
    return topic_view(PlanTopic.find_one(id=t["_id"]))


def rewrite_script(uid, tid: str) -> Dict:
    """Write the script again (and check it again) for a topic that is held or waiting to be read."""
    t = PlanTopic.find_one(id=oid(tid), user_id=str(uid))
    if not t:
        raise LookupError("topic")
    plan = get_plan(uid, t["plan_id"])
    if t["status"] not in ("script_ready", "held"):
        raise ValueError("This topic is not waiting for your check.")
    text = write_text(plan, t)
    verdict = _check(uid, plan, t, text["text"])
    PlanTopic.objects(id=t["_id"]).update(set__status="held" if not verdict["ok"] else "script_ready", set__script_title=text["title"], set__script_text=text["text"], set__checks=verdict)
    return topic_view(PlanTopic.find_one(id=t["_id"]))


def plan_budget(uid, pid: str) -> Dict:
    from app.services import faceless_results
    plan = get_plan(uid, pid)
    try:
        rows = faceless_results.rows_for(uid, pid, plan)
    except Exception:
        rows = None
    return budget.report(uid, plan, rows)


def plan_results(uid, pid: str) -> Dict:
    from app.services import faceless_results
    return faceless_results.results(uid, pid, get_plan(uid, pid), FORMATS)


def refresh_results(uid, pid: str) -> Dict:
    """Read the newest numbers from YouTube now (the studio also does it by itself every few hours)."""
    get_plan(uid, pid)
    from app.services import analytics_service
    return analytics_service.manual_sync(uid)


def _learned(uid, pid: str, plan: Dict) -> str:
    """What has worked on this channel, as one line for the planning prompts (empty until there are enough videos with numbers)."""
    from app.services import faceless_results
    h = faceless_results.hint(uid, pid, plan, FORMATS)
    return (f"What has worked on this channel so far (a hint only: keep the channel varied and never copy a title): {h}.\n") if h else ""


def plan_health(uid, pid: str) -> Dict:
    from app.engine import faceless_checks as FC
    plan = get_plan(uid, pid)
    rows = PlanTopic.find_all(plan_id=pid, order=("created_at",), limit=300)
    rows.sort(key=lambda t: (t.get("slot") is None, t.get("slot") or now(), t.get("created_at") or now()))
    return FC.variety({**plan, "formats": _formats_of(plan)}, rows)


def _auto_approve(plan: Dict, topics: list) -> int:
    """Control 'auto': the studio approves topics that pass the rules (never for a sensitive niche; a factual topic needs a source). The rest wait for a person."""
    if (plan.get("control") or "topics") != "auto" or plan.get("sensitive"):
        return 0
    from app.engine import faceless_checks as FC
    n = 0
    for t in topics:
        if not FC.topic_issues(plan, t.title, t.angle or "", t.format or plan.get("format") or "facts", bool(t.verified)):
            PlanTopic.objects(id=t.id, status="proposed").update(set__status="approved")
            n += 1
    return n


# ------------------------------------------------------------------ making by itself (slow, optional, never for sensitive niches)
def _looks_bad(uid, plan) -> bool:
    """True when the plan's own results say views are falling (needs enough videos with numbers, so a young channel is never paused by this)."""
    try:
        from app.services import faceless_results
        r = faceless_results.results(uid, str(plan.id), plan.to_mongo().to_dict(), FORMATS)
        return any(w.startswith("Views are falling") for w in r.get("warnings") or [])
    except Exception:
        return False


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
            for t in PlanTopic.find_all(plan_id=str(plan.id), status="making"):
                _sync(t)                                              # a video that finished or failed since the last tick is not "being made" any more
            if PlanTopic.total(plan_id=str(plan.id), status="making"):
                continue
            if plan.pause_on_bad and _looks_bad(uid, plan):
                ChannelPlan.objects(id=plan.id).update(set__auto_make=False)
                notes.notify(uid, "story", f"Automatic making paused for '{plan.name}'", "Views are falling. Look at the Results tab, change the topics or format, then switch it on again.", f"#/faceless/{plan.id}/results", "warn")
                continue
            approved = PlanTopic.find_all(plan_id=str(plan.id), status="approved", order=("created_at",))
            due = sorted([t for t in approved if t.get("slot") and now() - timedelta(days=3) <= t["slot"] <= now()], key=lambda t: t["slot"])      # the calendar: a topic is made on its day (a missed day is caught up for 3 days)
            nxt = due[:1]
            if not nxt:
                loose = [t for t in approved if not t.get("slot")]
                gap = timedelta(days=7.0 / max(1, len(plan_days(plan.to_mongo().to_dict()))))
                if loose and not (plan.last_made_at and now() - plan.last_made_at < gap):
                    nxt = loose[:1]                                   # topics with no day take turns at the plan's pace
                elif not approved:
                    notes.notify(uid, "story", f"'{plan.name}' has no approved topics", "Approve some topics so the next video can be made.", f"#/faceless/{plan.id}", "info", key=f"plan-empty-{plan.id}")
                    continue
                else:
                    continue
            try:
                made_t = make_topic(uid, str(nxt[0]["_id"]))
                started += 1 if made_t["status"] == "making" else 0          # a video held for a person is not "started"
            except budget.BudgetError as e:
                st = budget.state(plan.to_mongo().to_dict())
                notes.notify(uid, "story", f"'{plan.name}' is waiting for its weekly budget", str(e)[:200], f"#/faceless/{plan.id}/budget", "warn", key=f"fl-budget-stop-{plan.id}-{st['week_start']}")
                continue                                              # automatic making stays on and tries again next week
            except ValueError as e:
                if "already have a story" in str(e) or "very busy" in str(e):
                    continue                                          # try again at the next tick
                ChannelPlan.objects(id=plan.id).update(set__auto_make=False)      # something is wrong (tokens, limits ...): stop and say so
                notes.notify(uid, "story", f"Automatic making stopped for '{plan.name}'", str(e)[:200], f"#/faceless/{plan.id}", "warn")
        except Exception as e:
            print(f"[faceless] auto tick failed for {plan.id}: {type(e).__name__}: {str(e)[:120]}", flush=True)
    return started

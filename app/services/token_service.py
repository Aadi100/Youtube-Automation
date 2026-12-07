"""Token system: members pay for what a video actually used; the owner (who pays the AI and image services) sets the prices.

How a bill works
  1. When a video is queued, a RESERVE (hold) is taken from the member's balance, so nobody can start something they cannot pay for.
  2. While the pipeline runs it writes a usage record for every AI call, image, voice line, caption run and safety check
     (what the AI service itself reported: tokens in / tokens out ...). Failed calls are recorded as failed and are never billed.
  3. When the video is finished the usage is priced with the owner's price list. The member pays exactly that;
     the unused part of the reserve goes back. If the video fails or is cancelled the whole reserve goes back: nothing is charged.
  4. Every upload to YouTube has its own price (set by the owner): taken before the upload, returned if the upload fails.
  5. The owner is never charged, but gets the very same calculation as a record ("what this would have cost").
Every balance change is in the ledger, and every video keeps an itemised receipt.
"""
import math

LOW_TOKENS = 20          # below this a member is told their balance is running low
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from app.models import Job, System, TokenLedger, UsageEvent, User, Video, now, oid, raw

# Owner-editable. Prices are in studio tokens. "per_1k" = tokens charged per 1,000 AI tokens as reported by the AI service.
DEFAULT_PRICING = {
    "gemini_per_1k": 2.0,            # Gemini text and image-review calls (input + output)
    "deepseek_per_1k": 1.0,          # DeepSeek text calls (input + output)
    "claude_per_1k": 3.5,            # Claude (titles and descriptions when it is the chosen writer): input + output
    "image_free": 1.0,               # the Better thumbnail level: one background image from the free image service
    "image_flux": 2.0,               # the Best thumbnail level: one finished thumbnail drawn by FLUX (Gemini's planning is charged on top, per 1,000 AI tokens)
    "image_gemini": 5.0,             # one background image from Gemini (only when the Better level uses the Gemini image service in Settings)
    "tts_per_1k_chars": 0.0,         # narrator voice, per 1,000 characters (free service; raise it if you want to charge for server time)
    "tts_azure_per_1k_chars": 3.0,   # story narrator WITH FEELINGS (Azure Speech), per 1,000 characters: it costs you real money after the free allowance, so price it above the free voice
    "whisper_per_min": 0.0,          # captions: per minute of speech transcribed (runs on your server)
    "safety_local_per_clip": 0.0,    # the local nudity detector, per clip checked (runs on your server)
    "search_per_video": 0.5,         # finding the clip: search, sound analysis, picking the moment (charged only when a video is made)
    "render_short": 0.5,             # rendering a Short on the server (cutting, fades, effects)
    "render_compilation": 3.0,       # rendering a compilation
    "youtube_source": 1.0,           # searching: every clip found on YouTube (the search quota and the proxy data)
    "twitch_source": 0.4,            # searching: every clip found on Twitch
    "kick_source": 0.4,              # searching: every clip found on Kick
    "email_send": 0.3,               # every email sent to a member
    "story_script": 1.0,             # writing or splitting the script of a story video
    "story_scene_video": 8.0,        # one scene made by an AI VIDEO model (the characters really move). The model costs real money per second: price it above your cost
    "story_scene_motion": 0.3,       # one scene made from a picture with camera movement (no AI video model, cheap)
    "story_captions": 0.3,           # story video: burning captions into the scenes (once for each part)
    "story_render": 1.0,             # story video: making the finished video by itself at the end (once for each part)
    "story_redo_scene": 1.0,         # story video: making one picture (and its scene) again
    "story_music": 0.5,              # story video: background music from the studio's music library (once for each part)
    "story_series_extra": 0.5,       # story video: writing each part after the first (the story continues, the characters stay the same, every part ends on a cliffhanger)
    "social_caption": 1.0,           # one 'Rewrite with AI' for a TikTok / Instagram / Facebook caption (a failed rewrite is never charged)
    "trend_short": 2.0,              # Trending mode: looking at what is growing fastest for the game first (a Short); charged only when the video is made
    "trend_compilation": 8.0,        # the same for a compilation
    "server_per_video": 1.0,         # the server itself (CPU, disk, bandwidth, email service, domain, certificate): charged for every video made
    "finder_scan": 0.5,              # one Clip Finder scan (CPU and bandwidth)
    "editor_render": 0.3,            # one render in the Editor
    "faceless_check": 0.3,           # faceless channels (beta): the AI reads a written script for safety, quality and wrong facts (charged only when it ran)
    "faceless_research": 3.0,        # faceless channels (beta): one web research for ideas with sources (charged only when it worked)
    "faceless_topics": 1.0,          # faceless channels (beta): the AI suggests a batch of video topics (charged only when it worked)
    "type_fill": 0.1,                # "Make with AI" on the Types tab of Categories: the AI proposes a type's wording, searches and hashtags (charged only when it worked)
    "game_fill": 0.1,                # "Fill with AI" on the Games page: the AI researches a game and fills in the form (charged only when it worked)
    "storage_extra_gb_month": 1.0,   # each GB a member keeps above the free storage, per month (charged a little each day)
    "upload_short": 3.0,             # every upload of a Short to YouTube
    "upload_compilation": 8.0,       # every upload of a compilation
    "hold_short": 20.0,              # reserved when a Short is queued (the unused part is returned)
    "hold_compilation": 80.0,        # reserved when a compilation is queued
    "signup_bonus": 0,               # welcome gift for new members
    "daily_uploads": 1,              # uploads per member per day (the default; the owner can set it per member too)
}
INT_KEYS = {"signup_bonus", "daily_uploads"}


def pricing() -> Dict:
    doc = raw(System.objects(id="pricing").first()) or {}
    out = {}
    for k, v in DEFAULT_PRICING.items():
        x = doc.get(k, v)
        out[k] = int(x) if k in INT_KEYS else float(x)
    return out


def set_pricing(data: Dict) -> Dict:
    upd = {}
    for k in DEFAULT_PRICING:
        if k in data and data[k] not in (None, ""):
            try:
                v = float(data[k])
            except (TypeError, ValueError):
                raise ValueError(f"{k} must be a number")
            if not 0 <= v <= (1000 if k == "daily_uploads" else 100000):
                raise ValueError(f"{k} must be between 0 and {1000 if k == 'daily_uploads' else 100000}")
            upd[k] = int(v) if k in INT_KEYS else round(v, 4)
    if upd:
        System.objects(id="pricing").update_one(upsert=True, **{f"set__{k}": v for k, v in upd.items()})
    return pricing()


# What the services really charge the owner, in US dollars (the owner types these in; 0 = not entered / free tier). Used for records only.
REAL_COST_KEYS = ["gemini_in_per_1m", "gemini_out_per_1m", "deepseek_in_per_1m", "deepseek_out_per_1m", "claude_in_per_1m", "claude_out_per_1m", "claude_search_usd", "image_gemini_usd", "image_free_usd", "image_flux_usd", "story_video_usd", "azure_tts_usd_per_1k", "token_usd"]
TOKEN_USD_DEFAULT = 0.01      # what one studio token is worth in dollars (the owner sets it: it turns tokens billed into revenue)


def real_costs() -> Dict:
    doc = raw(System.objects(id="costs").first()) or {}
    return {k: float(doc.get(k, TOKEN_USD_DEFAULT if k == "token_usd" else 0)) for k in REAL_COST_KEYS}


def set_real_costs(data: Dict) -> Dict:
    upd = {}
    for k in REAL_COST_KEYS:
        if k in data and data[k] not in (None, ""):
            v = float(data[k])
            if not 0 <= v <= 100000:
                raise ValueError(f"{k} must be between 0 and 100000")
            upd[k] = v
    if upd:
        System.objects(id="costs").update_one(upsert=True, **{f"set__{k}": v for k, v in upd.items()})
    return real_costs()


def usd_of(kind: str, provider: str, tin: int, tout: int, units: float, r: Dict) -> float:
    """What one usage record really cost the owner in dollars, at the rates the owner entered."""
    if kind == "llm":
        a, b = ((r["gemini_in_per_1m"], r["gemini_out_per_1m"]) if provider == "gemini" else (r["claude_in_per_1m"], r["claude_out_per_1m"]) if provider == "claude"
                else (r["deepseek_in_per_1m"], r["deepseek_out_per_1m"]))
        return tin / 1e6 * a + tout / 1e6 * b
    if kind == "image":
        return units * (r["image_gemini_usd"] if provider == "gemini" else r["image_flux_usd"] if provider == "flux" else r["image_free_usd"])
    if kind == "web_search":
        return units * r["claude_search_usd"]
    if kind == "story" and provider in ("video", "redo_video"):        # one AI video scene
        return units * r["story_video_usd"]
    if kind == "tts" and provider == "azure":                          # the narrator with feelings, per 1,000 characters
        return units / 1000.0 * r["azure_tts_usd_per_1k"]
    return 0.0


def _up(x: float) -> int:
    return int(math.ceil(x - 1e-9)) if x > 0 else 0


def cost(mode: str, source: str = "") -> int:
    """What is reserved when a video of this kind is queued (the member pays only what is really used)."""
    p = pricing()
    return _up(p["hold_compilation"] if "compilation" in mode else p["hold_short"])


def is_free(user) -> bool:
    """A member who has never had a payment approved is on the free version (the owner never is)."""
    if not user or user.get("role") == "owner":
        return False
    from app.models import PaymentOrder
    return PaymentOrder.total(user_id=str(user["_id"]), status__in=["approved", "reversed"]) == 0


def balance(uid) -> int:
    u = User.objects(id=oid(str(uid))).only("tokens").first()
    return int(u.tokens or 0) if u else 0


def _ledger(uid, delta: int, after: int, reason: str, ref: Optional[str]) -> None:
    TokenLedger(user_id=str(uid), delta=delta, balance=after, reason=reason, ref=ref, t=now()).save()


def adjust(uid, delta: int, reason: str, ref: Optional[str] = None, lots: bool = True) -> int:
    """Add (or remove) tokens atomically. A removal that would go below zero raises ValueError. Returns the new balance.
    lots=False is for tokens that do not belong to a purchase lot (a welcome gift, a grant by the owner, a payment itself, an expiry)."""
    delta = int(delta)
    flt = {"id": oid(str(uid))}
    if delta < 0:
        flt["tokens__gte"] = -delta
    u = User.objects(**flt).modify(inc__tokens=delta, new=True)   # one atomic step: a balance can never go below zero
    if not u:
        raise ValueError("Not enough tokens.")
    _ledger(uid, delta, int(u.tokens), reason, ref)
    if lots:
        try:
            from app.services import token_lots
            token_lots.consume(uid, -delta) if delta < 0 else token_lots.restore(uid, delta)      # purchased tokens are spent first-to-expire first, and given back to the same lots
        except Exception as e:
            print(f"[tokens] lot bookkeeping failed: {e}", flush=True)
    if delta < 0 and u.role != "owner" and int(u.tokens) < LOW_TOKENS <= int(u.tokens) - delta:
        from app.services import notification_service as notes
        notes.notify(str(uid), "tokens", "Your token balance is low", f"You have {int(u.tokens)} tokens left. Buy more so your videos keep running.", "#/buy", "warn", key="lowtok")
    return int(u.tokens)


# ------------------------------------------------------------------ pricing the usage of one video
def price_event(e: Dict, p: Dict) -> float:
    """Tokens this one usage record costs at the owner's prices (a failed call costs nothing)."""
    if not e.get("ok", True):
        return 0.0
    k, prov = e.get("kind"), e.get("provider")
    if k == "llm":
        per = p["gemini_per_1k"] if prov == "gemini" else p["claude_per_1k"] if prov == "claude" else p["deepseek_per_1k"]
        return (int(e.get("tokens_in") or 0) + int(e.get("tokens_out") or 0)) / 1000.0 * per
    if k == "image":
        return float(e.get("units") or 1) * (p["image_gemini"] if prov == "gemini" else p["image_flux"] if prov == "flux" else p["image_free"])
    if k == "tts":
        return float(e.get("units") or 0) / 1000.0 * (p["tts_azure_per_1k_chars"] if prov == "azure" else p["tts_per_1k_chars"])
    if k == "whisper":
        return float(e.get("units") or 0) / 60.0 * p["whisper_per_min"]
    if k == "safety_local":
        return float(e.get("units") or 0) * p["safety_local_per_clip"]
    if k == "search":
        return float(e.get("units") or 0) * p["search_per_video"]
    if k == "render":
        return float(e.get("units") or 0) * (p["render_compilation"] if prov == "compilation" else p["render_short"])
    if k == "server":
        return float(e.get("units") or 0) * p["server_per_video"]
    if k == "trend":
        return float(e.get("units") or 0) * (p["trend_compilation"] if prov == "compilation" else p["trend_short"])
    if k == "story":                                              # a story video: the script, and every scene by the way it was made
        return float(e.get("units") or 0) * float(p.get({"script": "story_script", "video": "story_scene_video", "motion": "story_scene_motion", "captions": "story_captions", "render": "story_render", "redo": "story_redo_scene", "music": "story_music", "series": "story_series_extra", "redo_video": "story_scene_video"}.get(prov, "story_script")) or 0)
    if k == "source":
        return float(e.get("units") or 0) * float(p.get({"twitch": "twitch_source", "kick": "kick_source"}.get(prov, "youtube_source")) or 0)
    return 0.0


_LINES = {
    ("llm", "gemini"): ("AI text and safety review (Gemini)", "AI tokens"), ("llm", "deepseek"): ("AI text (DeepSeek)", "AI tokens"),
    ("llm", "claude"): ("Titles and thumbnails (Claude)", "AI tokens"),
    ("image", "gemini"): ("Images (Gemini)", "images"), ("image", "free"): ("Images (free service)", "images"), ("image", "flux"): ("Images (Best thumbnail)", "images"),
    ("tts", ""): ("Narrator voice", "characters"), ("whisper", ""): ("Captions (speech to text)", "minutes"),
    ("safety_local", ""): ("Local safety check", "clips"),
    ("search", ""): ("Finding the clip", "clips"), ("render", "short"): ("Video rendering", "videos"), ("render", "compilation"): ("Video rendering", "videos"),
    ("trend", "short"): ("Trending search", "videos"), ("trend", "compilation"): ("Trending search", "videos"), ("server", ""): ("Server usage", "videos"), ("source", "youtube"): ("Clip search (YouTube)", "clips"), ("source", "twitch"): ("Clip search (Twitch)", "clips"), ("source", "kick"): ("Clip search (Kick)", "clips"),
}


def member_label(label: str) -> Tuple[str, str]:
    """(plain label, unit to show or '') for a receipt line, with no platform or model names. Members see what was done, never which service did it."""
    low = (label or "").lower()
    prefix = "New audio: " if low.startswith("new audio: ") else ""
    if prefix:
        low = low[len(prefix):]
    if "thumbnail art direction" in low:
        return prefix + "Thumbnail design", ""
    if "(claude)" in low:                                  # Claude writes the title and description (it is no longer used for thumbnails)
        return prefix + "Titles and descriptions", ""
    if "ai text" in low or "safety review" in low:
        return prefix + "Writing and review", ""
    if low.startswith("images"):
        return prefix + "Pictures", "pictures"
    if "narrator" in low:
        return prefix + "Narrator voice", ""
    if "captions" in low:
        return prefix + "Captions", "minutes"
    if "safety check" in low:
        return prefix + "Safety check", ""
    if "finding the clip" in low:
        return prefix + "Finding the clip", ""
    if "video rendering" in low:
        return prefix + "Making the video", ""
    if "trending search" in low:
        return prefix + "Trending search", ""
    if "server usage" in low:
        return prefix + "Server usage", ""
    if "clip search" in low:
        return prefix + "Searching for clips", ""
    if "upload" in low:
        return prefix + "Upload to YouTube", "upload"
    return prefix + "Other", ""


def member_receipt(receipt: Optional[List[Dict]]) -> List[Dict]:
    """The itemised receipt as a member sees it: plain labels, lines of the same kind added together, no platform names, no AI token counts,
    and nothing that cost nothing."""
    merged: Dict[str, Dict] = {}
    for r in receipt or []:
        label, unit = member_label(r.get("label", ""))
        m = merged.setdefault(label, {"label": label, "unit": unit, "qty": 0.0, "tokens": 0.0})
        m["tokens"] += float(r.get("tokens") or 0)
        if unit:
            m["qty"] += float(r.get("qty") or 0)
    return [{"label": m["label"], "unit": m["unit"], "qty": round(m["qty"], 1) if m["unit"] else None, "tokens": round(m["tokens"], 2)} for m in merged.values() if round(m["tokens"], 2) > 0]


def price_events(events: List[Dict], p: Optional[Dict] = None) -> Tuple[float, List[Dict], Dict]:
    """(total tokens, itemised receipt, {event id: cost}) for the usage records of one video."""
    p = p or pricing()
    lines: Dict[tuple, Dict] = {}
    per_event: Dict = {}
    total = 0.0
    for e in events:
        c = price_event(e, p)
        per_event[e["_id"]] = c
        if not e.get("ok", True):
            continue
        k, prov = e.get("kind"), e.get("provider")
        key = (k, prov if k in ("llm", "image", "render", "source", "trend") else "")
        if key not in _LINES:
            continue
        label, unit = _LINES[key]
        qty = (int(e.get("tokens_in") or 0) + int(e.get("tokens_out") or 0)) if k == "llm" else float(e.get("units") or 0) / (60 if k == "whisper" else 1)
        ln = lines.setdefault(key, {"label": label, "unit": unit, "qty": 0.0, "tokens": 0.0})
        ln["qty"] += qty
        ln["tokens"] += c
        total += c
    receipt = [{"label": v["label"], "unit": v["unit"], "qty": round(v["qty"], 1), "tokens": round(v["tokens"], 2)} for v in lines.values()]
    return total, receipt, per_event


def _store_costs(job_id: str, video_id, total: float, receipt: List[Dict], per_event: Dict, charged: int, billed: bool, remake: bool = False) -> None:
    amount = _up(total)
    for eid, c in per_event.items():
        UsageEvent.objects(id=eid).update(set__cost=float(c), set__billed=billed)
    Job.update_fields(job_id, cost_tokens=amount, charged_tokens=charged, receipt=receipt)
    if video_id:
        if remake:    # making the video again with new audio: add to its bill, keep the first receipt
            v = Video.find_one(id=oid(str(video_id))) or {}
            fields = {"cost_tokens": int(v.get("cost_tokens") or 0) + amount, "charged_tokens": int(v.get("charged_tokens") or 0) + charged,
                      "receipt": list(v.get("receipt") or []) + [dict(r, label="New audio: " + r["label"]) for r in receipt]}
        else:
            fields = {"cost_tokens": amount, "charged_tokens": charged, "receipt": receipt}
        Video.update_where(id=oid(str(video_id)), fields=fields)


# ------------------------------------------------------------------ small paid actions (fractions of a token are collected until they make a whole one)
ACTIONS = {   # price key -> (usage kind, provider, ledger reason, what to call it in a message)
    "finder_scan": ("scan", "finder", "Clip Finder scan", "A Clip Finder scan"),
    "editor_render": ("edit", "editor", "Editor render", "An Editor render"),
    "game_fill": ("research", "game", "AI game setup (Games page)", "Filling in a game with AI"),
    "type_fill": ("research", "type", "AI category type (Categories page)", "Making a category type with AI"),
    "faceless_topics": ("research", "topics", "AI video topics (faceless channel)", "Suggesting video topics"),
    "faceless_research": ("research", "faceless", "Research with sources (faceless channel)", "A research with sources"),
    "faceless_check": ("research", "check", "Script check (faceless channel)", "A script check"),
    "email_send": ("email", "send", "Email sent to you", "An email"),
    "social_caption": ("social", "caption", "AI caption for another platform", "An AI caption"),
    "story_script": ("story", "script", "Story script", "A story script"),
    "story_redo_scene": ("story", "redo", "Story video: a scene made again", "Making a scene again"),
}


def _is_member(uid: str) -> bool:
    user = User.find_one(id=oid(str(uid)))
    return bool(user and user.get("role") != "owner")


def small_shortfall(uid, key: str) -> Optional[str]:
    """A message when a member cannot afford this action, else None. The owner is never stopped. A price of 0 is always fine."""
    price = float(pricing().get(key) or 0)
    if price <= 0 or not _is_member(uid):
        return None
    need, have = max(1, _up(price)), balance(uid)
    if have >= need:
        return None
    name = ACTIONS.get(key, ("", "", "", "This"))[3]
    return f"Not enough tokens: {name.lower()} costs {price:g} token{'' if price == 1 else 's'} and you have {have}. Ask the owner for more."


def charge_small(uid, amount: float, reason: str, kind: str, provider: str, units: float = 1.0, ref: Optional[str] = None) -> int:
    """Take `amount` tokens from a member for a small action. Fractions are collected on the account (token_frac) and only whole tokens are taken,
    so a 0.5-token action costs 1 token every second time. The owner is never charged, but the use is recorded for the reports. Returns tokens taken now."""
    amount = float(amount or 0)
    if amount <= 0:
        return 0
    member = _is_member(uid)
    taken = 0
    if member:
        col = User._get_collection()
        doc = col.find_one_and_update({"_id": oid(str(uid))}, {"$inc": {"token_frac": amount}}, return_document=True)
        whole = int(float((doc or {}).get("token_frac") or 0) + 1e-9)
        if whole >= 1:
            col.update_one({"_id": oid(str(uid))}, {"$inc": {"token_frac": -whole}})
            take = min(whole, balance(uid))
            if take > 0:
                adjust(uid, -take, reason, ref)
            taken = take
    try:
        UsageEvent(user_id=str(uid), video_id=ref, kind=kind, provider=provider, units=float(units), ok=True, cost=float(amount), billed=member, t=now()).save()
    except Exception:
        pass
    return taken


def charge_action(uid, key: str, ref: Optional[str] = None) -> int:
    """Charge a member the price of one small action (a scan, an Editor render, a research run). Never raises: a billing problem must not undo work."""
    try:
        kind, prov, reason, _name = ACTIONS[key]
        return charge_small(uid, float(pricing().get(key) or 0), reason, kind, prov, 1.0, ref)
    except Exception as e:
        print(f"[tokens] could not charge {key}: {e}")
        return 0


def adhoc_shortfall(uid: str, events: List[Dict]) -> Optional[str]:
    """A message if a member cannot afford a small paid action (a new AI picture, AI headline ideas); None if they can (or are the owner)."""
    user = User.find_one(id=oid(uid))
    if not user or user.get("role") == "owner":
        return None
    p = pricing()
    need = max(1, _up(sum(price_event({**e, "ok": True}, p) for e in events)))
    have = int(user.get("tokens") or 0)
    return None if have >= need else f"Not enough tokens: this costs {need} and you have {have}. Ask the owner for more."


def charge_adhoc(uid: str, video_id: str, events: List[Dict], reason: str) -> int:
    """Charge a small paid action that happens outside a video run. Members pay (at least 1 token); the owner is never charged but it is recorded."""
    p = pricing()
    user = User.find_one(id=oid(uid))
    member = bool(user and user.get("role") != "owner")
    costs = [price_event({**e, "ok": True}, p) for e in events]
    amount = max(1, _up(sum(costs))) if member and sum(costs) > 0 else 0
    if amount:
        adjust(uid, -amount, reason, video_id)
    for e, c in zip(events, costs):
        UsageEvent(user_id=uid, video_id=video_id, ok=True, cost=float(c), billed=member, t=now(), **e).save()
    return amount


def charge_job(user: Dict, mode: str, source: str, job_id: str) -> Tuple[int, Optional[str]]:
    """Reserve the tokens for a queued video. Returns (tokens reserved, error). The owner reserves nothing."""
    if user.get("role") == "owner":
        return 0, None
    c = cost(mode, source)
    if c <= 0:
        return 0, None
    try:
        adjust(user["_id"], -c, f"{'Compilation' if 'compilation' in mode else 'Short'} video: reserved (you pay only what is used)", job_id)
    except ValueError:
        return 0, (f"Not enough tokens: starting this video reserves {c} tokens (you pay only what it really uses, the rest comes back) "
                   f"and you have {balance(user['_id'])}. Ask the owner for more.")
    return c, None


def settle_job(job_id: str) -> int:
    """A video was made: price its real usage, take exactly that from the member, give back the unused reserve. Returns tokens charged."""
    j = Job.objects(id=oid(job_id), settled__ne=True).modify(set__settled=True)   # only one caller settles a job
    if not j:
        return 0
    hold, uid = int(j.tokens or 0), j.user_id
    events = UsageEvent.find_all(job_id=job_id)
    total, receipt, per_event = price_events(events)
    amount = _up(total)
    user = User.find_one(id=oid(str(uid))) if uid else None
    member = bool(user and user.get("role") != "owner")
    charged = 0
    if member:
        if amount <= hold:
            if hold - amount > 0:
                adjust(uid, hold - amount, "Refund: the unused part of the reserve", job_id)
            charged = amount
        else:
            take = min(amount - hold, balance(uid))
            if take > 0:
                adjust(uid, -take, "Extra usage beyond the reserve", job_id)
            charged = hold + take
    _store_costs(job_id, getattr(j, "video_id", None), total, receipt, per_event, charged, billed=member, remake=(getattr(j, "mode", "") == "remix"))
    return charged


def refund_job(job_id: str) -> int:
    """A video failed or was cancelled: the whole reserve goes back (nothing is charged). The usage is still recorded for the owner."""
    j = Job.objects(id=oid(job_id), tokens__gt=0, refunded__ne=True, settled__ne=True).modify(set__refunded=True)   # only one caller wins
    back = 0
    if j:
        adjust(j.user_id, int(j.tokens), "Refund: video was not made", job_id)
        back = int(j.tokens)
    j2 = Job.objects(id=oid(job_id), settled__ne=True).modify(set__settled=True)
    if j2:   # records only: what the failed run used
        total, receipt, per_event = price_events(UsageEvent.find_all(job_id=job_id))
        _store_costs(job_id, None, total, receipt, per_event, 0, billed=False)
    return back


# ------------------------------------------------------------------ uploads
def upload_fee(kind: Optional[str]) -> int:
    p = pricing()
    return _up(p["upload_compilation"] if kind == "compilation" else p["upload_short"])


def charge_upload(video: Dict) -> Tuple[int, Optional[str]]:
    """Take the upload fee before a video goes to YouTube. Returns (tokens charged, error). The owner is never charged."""
    uid = video.get("user_id")
    user = User.find_one(id=oid(str(uid))) if uid else None
    fee = upload_fee(video.get("kind"))
    if not user or user.get("role") == "owner" or fee <= 0:
        return 0, None
    if int(video.get("upload_fee") or 0) > 0:    # already paid for this upload (a retry)
        return int(video["upload_fee"]), None
    try:
        adjust(uid, -fee, f"Upload to YouTube ({video.get('kind') or 'video'})", str(video["_id"]))
    except ValueError:
        return 0, (f"Not enough tokens to upload: it costs {fee} and you have {balance(uid)}. "
                   f"Ask the owner for more; the upload then continues by itself.")
    Video.update_where(id=video["_id"], fields={"upload_fee": fee})
    return fee, None


def refund_upload(video_id) -> int:
    """The upload did not finish: give the fee back (once)."""
    v = Video.objects(id=oid(str(video_id)), upload_fee__gt=0).modify(set__upload_fee=0)
    if not v:
        return 0
    adjust(v.user_id, int(v.upload_fee), "Refund: the upload did not finish", str(video_id))
    return int(v.upload_fee)


def record_upload(video: Dict, charged: int) -> None:
    """An upload succeeded: keep it in the usage records (for the owner this is the 'would have cost' record)."""
    fee = upload_fee(video.get("kind"))
    try:
        UsageEvent(user_id=video.get("user_id"), video_id=str(video["_id"]), kind="upload", provider="youtube", units=1, ok=True,
                   cost=float(fee), billed=bool(charged), t=now()).save(force_insert=True)
        rec = {"label": "Upload to YouTube", "unit": "upload", "qty": 1, "tokens": float(fee)}
        Video.update_where(id=video["_id"], fields={"upload_cost_tokens": fee, "upload_charged": int(charged), "upload_receipt": rec})
    except Exception:
        pass


# ------------------------------------------------------------------ daily upload limit
def daily_limit(user: Optional[Dict]) -> Optional[int]:
    """Uploads per day this member may make; None = no limit (the owner)."""
    if not user or user.get("role") == "owner":
        return None
    lim = user.get("upload_limit")
    return int(lim) if lim is not None else int(pricing()["daily_uploads"])


def day_start() -> datetime:
    return datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)


def uploads_today(uid) -> int:
    u = str(uid)
    return Video.total(user_id=u, uploaded_at__gte=day_start()) + Video.total(user_id=u, upload_status="uploading")


def set_upload_limit(uid: str, limit) -> Optional[int]:
    """Per-member limit; empty / None = use the default."""
    if limit in (None, ""):
        User.objects(id=oid(uid)).update(unset__upload_limit=1)
        return None
    n = int(limit)
    if not 0 <= n <= 1000:
        raise ValueError("Uploads per day must be between 0 and 1000.")
    if not User.objects(id=oid(uid)).update(set__upload_limit=n):
        raise ValueError("user not found")
    return n


def ledger(uid, limit: int = 30) -> List[Dict]:
    return [{"delta": d.delta, "balance": d.balance, "reason": d.reason, "t": d.t.isoformat()}
            for d in TokenLedger.objects(user_id=str(uid)).order_by("-t").limit(limit)]

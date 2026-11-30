"""Service (the business logic): refunds of tokens that a member asks for because a video or story was not made well.

The flow
  1. The member opens the video (My videos) or the story receipt and presses "Ask for a refund", chooses a reason and writes what is wrong.
     The request keeps a copy of the receipt as it was, so the owner sees exactly what was paid for.
  2. It waits for the owner's review (the owner is told). The member can cancel it while it waits.
  3. The owner approves (all, or a smaller number of tokens) or declines with a note. An approval puts the tokens back on the account, written in the
     token history with the reason, and the member is told either way.
Rules: only your own item, only something that was charged, within the owner's number of days, one request per item, and a limit of requests waiting
at the same time. The owner is never charged, so the owner cannot ask. A story that failed is refunded by itself, so only finished stories can be asked about.
"""
import math
from datetime import timedelta
from typing import Dict, List, Optional

from app.models import RefundRequest, StoryJob, System, User, Video, now, oid
from app.services import token_service as tokens

CATEGORIES = [("look", "The pictures or the video look wrong"), ("voice", "The narrator or the captions are wrong"), ("idea", "It is not what I asked for"),
              ("incomplete", "It is cut short or incomplete"), ("other", "Something else")]
DEFAULTS = {"days": 14, "max_open": 3}


def settings() -> Dict:
    d = System.objects(id="refunds").first()
    s = dict(DEFAULTS)
    for k, v in ((d.to_mongo().to_dict() if d else {}) or {}).items():
        if k in DEFAULTS:
            s[k] = int(v)
    return s


def set_settings(data: Dict) -> Dict:
    upd = {}
    for k, (lo, hi) in (("days", (0, 365)), ("max_open", (1, 20))):
        if k in data and data[k] not in (None, ""):
            try:
                v = int(data[k])
            except (TypeError, ValueError):
                raise ValueError(f"{k} must be a whole number")
            if not lo <= v <= hi:
                raise ValueError(f"{k} must be from {lo} to {hi}")
            upd[k] = v
    if upd:
        System.objects(id="refunds").update_one(upsert=True, **{f"set__{k}": v for k, v in upd.items()})
    return settings()


def _iso(dt) -> Optional[str]:
    return dt.replace(tzinfo=None).isoformat() + "Z" if dt else None


def view(r: Dict) -> Dict:
    return {"id": str(r["_id"]), "kind": r.get("kind"), "ref": r.get("ref"), "title": r.get("title") or "", "category": r.get("category"), "category_name": dict(CATEGORIES).get(r.get("category"), ""),
            "text": r.get("text") or "", "paid": int(r.get("paid") or 0), "requested": int(r.get("requested") or 0), "approved": int(r.get("approved") or 0), "status": r.get("status"),
            "note": r.get("note") or "", "snapshot": r.get("snapshot") or {}, "created_at": _iso(r.get("created_at")), "decided_at": _iso(r.get("decided_at"))}


def _item(uid, kind: str, ref: str) -> Dict:
    """The paid thing: {title, paid, created_at, snapshot}. Raises LookupError when it is not this member's."""
    try:
        _id = oid(str(ref))
    except Exception:
        raise LookupError("item")
    if kind == "video":
        d = Video.find_one(id=_id, user_id=str(uid))
        if not d:
            raise LookupError("item")
        paid = int(d.get("charged_tokens") or 0) + int(d.get("upload_charged") or 0)
        return {"title": d.get("title") or "Video", "paid": paid, "created_at": d.get("created_at"), "snapshot": {"lines": tokens.member_receipt(d.get("receipt") or []), "total": paid, "kind": "video"}}
    if kind == "story":
        d = StoryJob.find_one(id=_id, user_id=str(uid))
        if not d or d.get("status") != "done":
            raise LookupError("item")
        r = d.get("receipt") or {}
        paid = int(d.get("charged") or 0) + int(round(float(r.get("later") or 0)))
        return {"title": (d.get("script") or {}).get("title") or "Story video", "paid": paid, "created_at": d.get("created_at"),
                "snapshot": {"lines": r.get("lines") or [], "held": r.get("held"), "used": r.get("used"), "returned": r.get("returned"), "later": r.get("later"), "discount": r.get("discount"), "total": paid, "kind": "story"}}
    raise LookupError("item")


def _refunded(uid, kind: str, ref: str) -> int:
    return sum(int(r.get("approved") or 0) for r in RefundRequest.find_all(user_id=str(uid), kind=kind, ref=str(ref), status="approved"))


def check(uid, kind: str, ref: str) -> Dict:
    """Can this member ask for a refund for this item, and if not, why (in plain words). Also the request already made, if any."""
    out = {"can": False, "why": "", "title": "", "paid": 0, "max": 0, "request": None, "days": settings()["days"], "categories": [{"id": k, "name": n} for k, n in CATEGORIES]}
    u = User.find_one(id=oid(str(uid))) or {}
    try:
        it = _item(uid, kind, ref)
    except LookupError:
        out["why"] = "This is not one of your finished videos."
        return out
    out.update(title=it["title"], paid=it["paid"])
    mine = [r for r in RefundRequest.find_all(user_id=str(uid), kind=kind, ref=str(ref), order=("-created_at",)) if r.get("status") != "cancelled"]
    if mine:
        out["request"] = view(mine[0])
        out["why"] = {"pending": "Your request is waiting for review.", "approved": "This was already refunded.", "declined": "This request was answered. A request can be made once for each video."}.get(mine[0].get("status"), "")
        return out
    s = settings()
    if u.get("role") == "owner":
        out["why"] = "The owner is never charged, so there is nothing to refund."
    elif s["days"] <= 0:
        out["why"] = "Refunds are switched off."
    elif it["paid"] <= 0:
        out["why"] = "Nothing was charged for this."
    elif it["created_at"] and now() - it["created_at"] > timedelta(days=s["days"]):
        out["why"] = f"A refund can be asked for within {s['days']} days of making it."
    elif RefundRequest.total(user_id=str(uid), status="pending") >= s["max_open"]:
        out["why"] = f"You already have {s['max_open']} requests waiting for review. Wait for an answer first."
    else:
        out["can"], out["max"] = True, it["paid"] - _refunded(uid, kind, ref)
    return out


def request(uid, kind: str, ref: str, category: str, text: str, amount=None) -> Dict:
    c = check(uid, kind, ref)
    if not c["can"]:
        raise ValueError(c["why"] or "A refund cannot be asked for this.")
    if category not in dict(CATEGORIES):
        raise ValueError("Choose what is wrong.")
    text = " ".join(str(text or "").split())
    if len(text) < 10:
        raise ValueError("Say what is wrong in a few words (at least 10 characters), so the owner can judge it.")
    try:
        amt = int(amount) if amount not in (None, "") else c["max"]
    except (TypeError, ValueError):
        raise ValueError("The number of tokens must be a whole number.")
    if not 1 <= amt <= c["max"]:
        raise ValueError(f"You can ask for 1 to {c['max']} tokens.")
    it = _item(uid, kind, ref)
    r = RefundRequest(user_id=str(uid), kind=kind, ref=str(ref), title=it["title"][:120], category=category, text=text[:1000], paid=it["paid"], requested=amt, status="pending",
                      snapshot=it["snapshot"], created_at=now()).save()
    try:
        from app.services import notification_service as notes
        u = User.find_one(id=oid(str(uid))) or {}
        notes.notify_owner("refund", f"{u.get('name') or u.get('email') or 'A member'} asks for a refund", f"{it['title']}: {amt} tokens. {dict(CATEGORIES)[category]}.", "#/refunds", "info", key=f"refund-{r.id}")
    except Exception:
        pass
    return view(RefundRequest.find_one(id=r.id))


def list_mine(uid) -> List[Dict]:
    return [view(r) for r in RefundRequest.find_all(user_id=str(uid), order=("-created_at",), limit=50)]


def cancel(uid, rid: str) -> Dict:
    r = RefundRequest.objects(id=oid(rid), user_id=str(uid), status="pending").modify(set__status="cancelled", set__decided_at=now(), new=True)
    if not r:
        raise ValueError("This request is not waiting any more.")
    return view(RefundRequest.find_one(id=r.id))


def list_all(status: str = "") -> Dict:
    q = {}
    if status == "pending":
        q["status"] = "pending"
    elif status == "answered":
        q["status__in"] = ["approved", "declined"]
    rows = RefundRequest.find_all(order=("created_at",) if status == "pending" else ("-created_at",), limit=200, **q)
    users = {str(u["_id"]): u for u in User.find_all(id__in=[oid(x) for x in {r.get("user_id") for r in rows} if x])}
    out = []
    for r in rows:
        u = users.get(r.get("user_id")) or {}
        out.append({**view(r), "member": u.get("name") or u.get("email") or "(deleted)", "email": u.get("email", "")})
    return {"requests": out, "waiting": RefundRequest.total(status="pending")}


def decide(owner_uid, rid: str, approve: bool, amount=None, note: str = "") -> Dict:
    note = " ".join(str(note or "").split())[:500]
    cur = RefundRequest.find_one(id=oid(rid))
    if not cur:
        raise LookupError("request")
    if cur.get("status") != "pending":
        raise ValueError("This request was already answered.")
    amt = 0
    if approve:
        try:
            amt = int(amount) if amount not in (None, "") else int(cur.get("requested") or 0)
        except (TypeError, ValueError):
            raise ValueError("The number of tokens must be a whole number.")
        room = int(cur.get("paid") or 0) - _refunded(cur["user_id"], cur["kind"], cur["ref"])
        if not 1 <= amt <= room:
            raise ValueError(f"A refund can be 1 to {room} tokens.")
    elif len(note) < 3:
        raise ValueError("Write a short reason when you decline, so the member understands.")
    got = RefundRequest.objects(id=oid(rid), status="pending").modify(set__status="approved" if approve else "declined", set__approved=amt, set__note=note, set__decided_at=now(), set__decided_by=str(owner_uid), new=True)
    if not got:
        raise ValueError("This request was already answered.")
    if approve:
        try:
            tokens.adjust(cur["user_id"], amt, f"Refund: {cur.get('title') or 'video'}", str(rid))
        except Exception as e:                                                     # the tokens could not be put back: the request waits again
            RefundRequest.objects(id=oid(rid)).update_one(set__status="pending", set__approved=0, unset__decided_at=True)
            raise ValueError(f"The tokens could not be returned ({str(e)[:80]}). The request is still waiting.")
    try:
        from app.services import notification_service as notes
        title = cur.get("title") or "your video"
        if approve:
            notes.notify(cur["user_id"], "refund", f"Refund approved: {amt} tokens returned", f"{title}.{' ' + note if note else ''}", "#/usage", "success")
        else:
            notes.notify(cur["user_id"], "refund", "Your refund request was declined", f"{title}. {note}", "#/usage", "warn")
    except Exception:
        pass
    return view(RefundRequest.find_one(id=oid(rid)))

"""Service (the business logic): members who need the owner's approval before they may connect their YouTube channel.

A switch (Studio -> Members -> YouTube requests) turns the rule on or off. While it is OFF nothing changes. While it is ON a member cannot connect YouTube
until the owner approves a request they send. Members who already have a channel connected are not locked out, the owner is never asked, and everything
except connecting YouTube keeps working for everybody. The owner approves every request by hand (there is no automatic approval, not even for paying members).
"""
from typing import Dict, List, Optional

from app.models import AccessRequest, PaymentOrder, System, User, YtAccount, now, oid
from app.services import token_service as tokens

DOC = "access"


def yt_gate_on() -> bool:
    return bool((System.find_one(id=DOC) or {}).get("yt_approval"))


def set_yt_gate(on: bool) -> bool:
    System.set_fields(DOC, {"yt_approval": bool(on)}, upsert=True)
    return yt_gate_on()


def _iso(dt) -> Optional[str]:
    return dt.replace(tzinfo=None).isoformat() + "Z" if dt else None


def view(r: Dict) -> Dict:
    return {"id": str(r["_id"]), "status": r.get("status"), "note": r.get("note") or "", "created_at": _iso(r.get("created_at")), "decided_at": _iso(r.get("decided_at"))}


def _latest(uid) -> Optional[Dict]:
    rows = AccessRequest.find_all(user_id=str(uid), kind="youtube", order=("-created_at",), limit=1)
    return rows[0] if rows else None


def yt_allowed(uid) -> bool:
    """May this member connect their YouTube channel?"""
    if not yt_gate_on():
        return True
    u = User.find_one(id=oid(str(uid))) or {}
    if u.get("role") == "owner" or YtAccount.objects(user_id=str(uid)).first():
        return True
    last = _latest(uid)
    return bool(last and last.get("status") == "approved")


def yt_state(uid) -> Dict:
    """What the member's Connections page needs: is approval required, may they connect, and where their request stands."""
    last = _latest(uid)
    return {"gate": yt_gate_on(), "allowed": yt_allowed(uid), "request": view(last) if last else None}


def request_youtube(uid) -> Dict:
    u = User.find_one(id=oid(str(uid))) or {}
    if yt_allowed(uid):
        raise ValueError("You can connect your YouTube channel already.")
    last = _latest(uid)
    if last and last.get("status") == "pending":
        return view(last)
    r = AccessRequest(user_id=str(uid), kind="youtube", status="pending", created_at=now()).save()
    try:
        from app.services import notification_service as notes
        notes.notify_owner("access", f"{u.get('name') or u.get('email') or 'A member'} asks to connect YouTube", "Approve or reject the request.", "#/access", "info", key=f"access-{r.id}")
    except Exception:
        pass
    return view(AccessRequest.find_one(id=r.id))


def cancel(uid) -> Dict:
    r = AccessRequest.objects(user_id=str(uid), kind="youtube", status="pending").modify(set__status="cancelled", set__decided_at=now(), new=True)
    if not r:
        raise ValueError("No request is waiting.")
    return view(AccessRequest.find_one(id=r.id))


# ---- the owner
def list_all(status: str = "pending") -> Dict:
    q = {"status": "pending"} if status == "pending" else {"status__in": ["approved", "rejected", "revoked"]}
    rows = AccessRequest.find_all(kind="youtube", order=("created_at",) if status == "pending" else ("-created_at",), limit=200, **q)
    users = {str(u["_id"]): u for u in User.find_all(id__in=[oid(x) for x in {r.get("user_id") for r in rows} if x])}
    out = []
    for r in rows:
        u = users.get(r.get("user_id")) or {}
        out.append({**view(r), "member": u.get("name") or u.get("email") or "(deleted)", "email": u.get("email", ""), "tokens": int(u.get("tokens") or 0),
                    "paid": PaymentOrder.total(user_id=r.get("user_id"), status__in=["approved", "reversed"]) > 0, "connected": bool(YtAccount.objects(user_id=r.get("user_id")).first())})
    return {"requests": out, "waiting": AccessRequest.total(kind="youtube", status="pending"), "gate": yt_gate_on()}


def decide(owner_uid, rid: str, approve: bool, note: str = "") -> Dict:
    note = " ".join(str(note or "").split())[:500]
    cur = AccessRequest.find_one(id=oid(rid))
    if not cur:
        raise LookupError("request")
    if not approve and len(note) < 3:
        raise ValueError("Write a short reason when you reject, so the member understands.")
    got = AccessRequest.objects(id=cur["_id"], status="pending").modify(set__status="approved" if approve else "rejected", set__note=note, set__decided_at=now(), set__decided_by=str(owner_uid), new=True)
    if not got:
        raise ValueError("This request was already answered.")
    _tell(cur["user_id"], "YouTube approved: you can connect your channel now" if approve else "Your YouTube request was not approved",
          ("Open My profile -> Connections and press Connect YouTube." + (f" {note}" if note else "")) if approve else note, "success" if approve else "warn")
    return view(AccessRequest.find_one(id=cur["_id"]))


def revoke(owner_uid, rid: str, note: str = "") -> Dict:
    """Take an approval back. The member's channel stays connected if it already is; they cannot connect again until approved again."""
    note = " ".join(str(note or "").split())[:500]
    if len(note) < 3:
        raise ValueError("Write why you take the approval back.")
    got = AccessRequest.objects(id=oid(rid), status="approved").modify(set__status="revoked", set__note=note, set__decided_at=now(), set__decided_by=str(owner_uid), new=True)
    if not got:
        raise ValueError("Only an approved request can be taken back.")
    _tell(got.user_id, "Your YouTube approval was taken back", note, "warn")
    return view(AccessRequest.find_one(id=got.id))


def _tell(uid: str, title: str, body: str, level: str) -> None:
    try:
        from app.services import notification_service as notes
        notes.notify(uid, "access", title, body, "#/profile/connections", level)
    except Exception:
        pass

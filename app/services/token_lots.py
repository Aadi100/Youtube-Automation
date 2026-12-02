"""Purchased tokens expire. Every approved payment makes a LOT (tokens + bonus, valid for N days, 60 by default); free tokens (welcome gift, owner grants) never expire.

A member has one balance. The lots only say how much of it came from purchases and when that part runs out:
  - spending takes from the lot that expires first;
  - tokens given back (a refund, the unused part of a reserve) go back into the lots they were taken from, so returning tokens never makes them permanent;
  - when a lot's time is up, what is left of it (and still in the balance) is removed and written in the token history.
The member is told 7 days before.
"""
from datetime import timedelta
from typing import Dict, Optional

from app.models import PaymentOrder, TokenLot, now, oid

WARN_DAYS = 7


def grant(uid, amount: int, order_id: str, code: str, days: int) -> Optional[Dict]:
    """A purchase: remember how much of the balance expires and when. days = 0 means never."""
    if int(days or 0) <= 0 or int(amount) <= 0:
        return None
    lot = TokenLot(user_id=str(uid), order_id=str(order_id), code=code or "", amount=int(amount), remaining=int(amount), created_at=now(), expires_at=now() + timedelta(days=int(days))).save()
    return {"id": str(lot.id), "expires_at": lot.expires_at}


def _live(uid):
    return TokenLot.objects(user_id=str(uid), expired__ne=True, remaining__gt=0).order_by("expires_at")


def consume(uid, amount: int, prefer_order: str = "") -> int:
    """Spending: take from the lots that expire first (or from one order's lot first). Returns how much was taken from lots."""
    left, taken = int(amount), 0
    lots = list(_live(uid))
    if prefer_order:
        lots.sort(key=lambda x: x.order_id != str(prefer_order))
    for lot in lots:
        if left <= 0:
            break
        use = min(int(lot.remaining), left)
        if use > 0 and TokenLot.objects(id=lot.id, remaining__gte=use).update_one(inc__remaining=-use):
            left -= use
            taken += use
    return taken


def restore(uid, amount: int) -> int:
    """Tokens given back: refill the lots that were spent from (earliest expiry first). Anything beyond that stays a normal, non-expiring balance."""
    left, put = int(amount), 0
    for lot in TokenLot.objects(user_id=str(uid), expired__ne=True).order_by("expires_at"):
        room = int(lot.amount) - int(lot.remaining)
        if left <= 0:
            break
        if room > 0:
            add = min(room, left)
            TokenLot.objects(id=lot.id).update_one(inc__remaining=add)
            left -= add
            put += add
    return put


def summary(uid, balance: int) -> Dict:
    """For the member's pages: how many of the tokens they hold expire, and when the first ones do."""
    lots = [x for x in _live(uid)]
    if not lots:
        return {"expiring": 0, "next": None, "lots": []}
    at_risk = min(int(balance), sum(int(x.remaining) for x in lots))
    return {"expiring": at_risk, "next": lots[0].expires_at.replace(tzinfo=None).isoformat() + "Z",
            "lots": [{"tokens": int(x.remaining), "expires_at": x.expires_at.replace(tzinfo=None).isoformat() + "Z", "code": x.code} for x in lots]}


def expire_due() -> int:
    """Run now and then (the maintenance worker, hourly): warn about lots that end soon and remove the tokens of lots that ended. Returns how many lots expired."""
    from app.services import notification_service as notes
    from app.services import token_service as tokens
    n = 0
    soon = now() + timedelta(days=WARN_DAYS)
    for lot in TokenLot.objects(expired__ne=True, remaining__gt=0, warned__ne=True, expires_at__lte=soon, expires_at__gt=now()):
        left = min(int(lot.remaining), tokens.balance(lot.user_id))
        TokenLot.objects(id=lot.id).update_one(set__warned=True)
        if left > 0:
            notes.notify(lot.user_id, "tokens", f"{left:,} tokens expire on {lot.expires_at.strftime('%d %b %Y')}", "Tokens you buy are valid for a limited time. Use them before then, or buy more any time.", "#/buy", "warn", key=f"exp-{lot.id}")
    for lot in TokenLot.objects(expired__ne=True, expires_at__lte=now()):
        if not TokenLot.objects(id=lot.id, expired__ne=True).update_one(set__expired=True):
            continue
        take = min(int(lot.remaining), tokens.balance(lot.user_id))
        if take > 0:
            try:
                tokens.adjust(lot.user_id, -take, f"Tokens expired (order {lot.code})", str(lot.order_id), lots=False)
                notes.notify(lot.user_id, "tokens", f"{take:,} tokens expired", f"They were bought with order {lot.code} and were valid until {lot.expires_at.strftime('%d %b %Y')}. Buy more any time.", "#/buy", "warn")
            except Exception as e:
                print(f"[tokens] could not expire a lot: {e}", flush=True)
        TokenLot.objects(id=lot.id).update_one(set__remaining=0)
        n += 1
    return n
